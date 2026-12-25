"""Resumable SQLite task store and conservative budget gate."""

import json
import math
import os
import sqlite3
from contextlib import contextmanager
from typing import Dict, List, Optional
from uuid import uuid4

from .errors import BudgetError, ValidationError
from .types import ProviderTask, TaskStatus, TERMINAL_STATUSES, utc_now


class BudgetPolicy:
    """Reject paid work that cannot be bounded by the project's configured budget."""

    def __init__(self, limit_usd: Optional[float]):
        if limit_usd is not None and (not math.isfinite(limit_usd) or limit_usd < 0):
            raise ValidationError("budget limit cannot be negative")
        self.limit_usd = limit_usd

    def check(self, estimate_usd: Optional[float], committed_usd: float = 0.0) -> None:
        if self.limit_usd is None:
            return
        if estimate_usd is None:
            raise BudgetError("A cost estimate is required when a project budget is enabled")
        if (not math.isfinite(estimate_usd) or not math.isfinite(committed_usd)
                or estimate_usd < 0 or committed_usd < 0):
            raise ValidationError("cost values cannot be negative")
        if committed_usd + estimate_usd > self.limit_usd:
            raise BudgetError("Estimated task cost exceeds the remaining project budget")


class TaskStore:
    """Stores provider tasks locally; output URLs may expire, so save files promptly."""

    def __init__(self, database_path: str):
        self.database_path = os.path.abspath(database_path)
        os.makedirs(os.path.dirname(self.database_path), exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _init_db(self):
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                project_id TEXT,
                provider TEXT NOT NULL,
                provider_task_id TEXT NOT NULL,
                status TEXT NOT NULL,
                estimated_cost_usd REAL,
                actual_cost_usd REAL,
                currency TEXT NOT NULL DEFAULT 'USD',
                reconciled_at TEXT,
                request_hash TEXT,
                output_uris_json TEXT NOT NULL DEFAULT '[]',
                local_path TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}'
            )""")
            # Smoothly migrate older SQLite task databases without dropping history.
            columns = {row["name"] for row in db.execute("PRAGMA table_info(tasks)").fetchall()}
            for col_name, col_def in (
                ("currency", "TEXT NOT NULL DEFAULT 'USD'"),
                ("reconciled_at", "TEXT"),
                ("request_hash", "TEXT"),
            ):
                if col_name not in columns:
                    db.execute("ALTER TABLE tasks ADD COLUMN %s %s" % (col_name, col_def))
            db.execute("CREATE INDEX IF NOT EXISTS ix_tasks_project_status ON tasks(project_id, status)")
            db.execute("CREATE INDEX IF NOT EXISTS ix_tasks_request_hash ON tasks(request_hash)")

    @staticmethod
    def _task_id(task: ProviderTask) -> str:
        return str(task.metadata.get("local_task_id") or task.task_id)

    def save(self, task: ProviderTask, project_id: Optional[str] = None) -> str:
        task_id = self._task_id(task)
        now = task.updated_at or utc_now()
        metadata = dict(task.metadata)
        metadata.pop("local_task_id", None)
        with self._connect() as db:
            existing = db.execute("SELECT status, request_hash, currency, reconciled_at FROM tasks WHERE id=?", (task_id,)).fetchone()
            if existing:
                old_status = TaskStatus(existing["status"])
                if old_status in TERMINAL_STATUSES and task.status != old_status:
                    raise ValidationError("Cannot change a terminal task from %s to %s" % (old_status.value, task.status.value))
                req_hash = task.request_hash or existing["request_hash"]
                currency = task.currency or existing["currency"] or "USD"
                reconciled_at = task.reconciled_at or existing["reconciled_at"]
                db.execute("""UPDATE tasks SET provider=?, provider_task_id=?, status=?, estimated_cost_usd=?,
                    actual_cost_usd=?, currency=?, reconciled_at=?, request_hash=?,
                    output_uris_json=?, local_path=?, error=?, updated_at=?, metadata_json=?
                    WHERE id=?""", (task.provider, task.task_id, task.status.value, task.estimated_cost_usd,
                    task.actual_cost_usd, currency, reconciled_at, req_hash,
                    json.dumps(task.output_uris), task.local_path, task.error, now,
                    json.dumps(metadata, ensure_ascii=False), task_id))
            else:
                db.execute("""INSERT INTO tasks(id, project_id, provider, provider_task_id, status,
                    estimated_cost_usd, actual_cost_usd, currency, reconciled_at, request_hash,
                    output_uris_json, local_path, error, created_at, updated_at, metadata_json)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (task_id, project_id, task.provider, task.task_id, task.status.value,
                     task.estimated_cost_usd, task.actual_cost_usd, task.currency or "USD",
                     task.reconciled_at, task.request_hash,
                     json.dumps(task.output_uris), task.local_path, task.error, task.created_at, now,
                     json.dumps(metadata, ensure_ascii=False)))
        return task_id

    def get(self, task_id: str) -> Optional[Dict[str, object]]:
        with self._connect() as db:
            row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    @staticmethod
    def _row_to_dict(row) -> Dict[str, object]:
        result = dict(row)
        result["status"] = TaskStatus(result["status"])
        result["output_uris"] = json.loads(result.pop("output_uris_json"))
        result["metadata"] = json.loads(result.pop("metadata_json"))
        return result

    def find_by_request_hash(self, request_hash: str, project_id: Optional[str] = None,
                             statuses: Optional[List[TaskStatus]] = None) -> Optional[Dict[str, object]]:
        """Find the newest matching task for duplicate-generation protection and cache reuse."""
        if not request_hash:
            return None
        allowed = statuses or [TaskStatus.COMPLETED, TaskStatus.PROCESSING, TaskStatus.SUBMITTED, TaskStatus.PENDING]
        placeholders = ",".join("?" for _ in allowed)
        query = "SELECT * FROM tasks WHERE request_hash=? AND status IN (%s)" % placeholders
        args: List[object] = [request_hash] + [s.value for s in allowed]
        if project_id is not None:
            query += " AND project_id=?"
            args.append(project_id)
        query += " ORDER BY updated_at DESC LIMIT 1"
        with self._connect() as db:
            row = db.execute(query, args).fetchone()
        return self._row_to_dict(row) if row else None

    def reconcile_cost(self, task_id: str, actual_cost_usd: float, currency: str = "USD") -> Dict[str, object]:
        """Record actual billed provider cost and compute reconciliation timestamp."""
        if not math.isfinite(actual_cost_usd) or actual_cost_usd < 0:
            raise ValidationError("actual_cost_usd must be finite and non-negative")
        now = utc_now()
        with self._connect() as db:
            existing = db.execute("SELECT id FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not existing:
                raise ValidationError("Unknown task id for cost reconciliation: %s" % task_id)
            db.execute("UPDATE tasks SET actual_cost_usd=?, currency=?, reconciled_at=?, updated_at=? WHERE id=?",
                       (float(actual_cost_usd), currency, now, now, task_id))
        return self.get(task_id)

    def cost_summary(self, project_id: Optional[str] = None) -> Dict[str, object]:
        """Return estimated vs actual spend, variance, and per-task cost breakdown."""
        query = "SELECT * FROM tasks"
        args: List[object] = []
        if project_id is not None:
            query += " WHERE project_id=?"
            args.append(project_id)
        query += " ORDER BY created_at"
        with self._connect() as db:
            rows = [self._row_to_dict(r) for r in db.execute(query, args).fetchall()]
        estimated = 0.0
        actual = 0.0
        committed = 0.0
        unreconciled = 0
        breakdown = []
        for row in rows:
            est = float(row["estimated_cost_usd"] or 0.0)
            act = row["actual_cost_usd"]
            if row["status"] != TaskStatus.FAILED:
                estimated += est
                committed += float(act if act is not None else est)
            if act is not None:
                actual += float(act)
            elif row["status"] != TaskStatus.FAILED and row["estimated_cost_usd"] is not None:
                unreconciled += 1
            breakdown.append({
                "id": row["id"],
                "project_id": row["project_id"],
                "provider": row["provider"],
                "provider_task_id": row["provider_task_id"],
                "status": row["status"].value,
                "request_hash": row.get("request_hash"),
                "estimated_cost_usd": row["estimated_cost_usd"],
                "actual_cost_usd": act,
                "variance_usd": (round(float(act) - est, 6) if act is not None and row["estimated_cost_usd"] is not None else None),
                "reconciled_at": row.get("reconciled_at"),
                "currency": row.get("currency", "USD"),
            })
        return {
            "project_id": project_id,
            "task_count": len(rows),
            "estimated_total_usd": round(estimated, 6),
            "actual_total_usd": round(actual, 6),
            "committed_total_usd": round(committed, 6),
            "variance_usd": round(actual - estimated, 6),
            "unreconciled_count": unreconciled,
            "tasks": breakdown,
        }

    def list_resumable(self, project_id: Optional[str] = None) -> List[Dict[str, object]]:
        terminal = tuple(status.value for status in TERMINAL_STATUSES)
        query = "SELECT id FROM tasks WHERE status NOT IN (?,?,?)"
        args = list(terminal)
        if project_id is not None:
            query += " AND project_id=?"
            args.append(project_id)
        query += " ORDER BY created_at"
        with self._connect() as db:
            ids = [row["id"] for row in db.execute(query, args).fetchall()]
        return [self.get(task_id) for task_id in ids]

    def committed_cost(self, project_id: str) -> float:
        with self._connect() as db:
            row = db.execute("""SELECT COALESCE(SUM(COALESCE(actual_cost_usd, estimated_cost_usd, 0)),0) AS total
                FROM tasks WHERE project_id=? AND status != ?""", (project_id, TaskStatus.FAILED.value)).fetchone()
        return float(row["total"])

    def create_local_id(self) -> str:
        return str(uuid4())

    def reserve_pending(self, provider: str, project_id: Optional[str], estimate_usd: Optional[float],
                        budget_limit_usd: Optional[float], metadata: Optional[Dict[str, object]] = None,
                        request_hash: Optional[str] = None, currency: str = "USD") -> str:
        """Atomically reserve estimated project spend before calling a paid provider."""
        if budget_limit_usd is not None and not project_id:
            raise BudgetError("project_id is required when a project budget is enabled")
        BudgetPolicy(budget_limit_usd).check(estimate_usd, 0.0)
        local_id = self.create_local_id()
        now = utc_now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if budget_limit_usd is not None:
                row = db.execute("""SELECT COALESCE(SUM(COALESCE(actual_cost_usd, estimated_cost_usd, 0)),0) AS total
                    FROM tasks WHERE project_id=? AND status != ?""", (project_id, TaskStatus.FAILED.value)).fetchone()
                BudgetPolicy(budget_limit_usd).check(estimate_usd, float(row["total"]))
            db.execute("""INSERT INTO tasks(id, project_id, provider, provider_task_id, status,
                estimated_cost_usd, actual_cost_usd, currency, reconciled_at, request_hash,
                output_uris_json, local_path, error, created_at, updated_at, metadata_json)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (local_id, project_id, provider, local_id, TaskStatus.PENDING.value, estimate_usd, None,
                 currency, None, request_hash, "[]", None, None, now, now,
                 json.dumps(metadata or {}, ensure_ascii=False)))
        return local_id
