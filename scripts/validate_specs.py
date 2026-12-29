#!/usr/bin/env python3
"""Batch JSON spec validator and Arabic TTS narration auditor across all 7 studio skills.

Read-only tool: validates JSON syntax, matching schemas/*.schema.json (when installed),
and audits spoken Arabic fields using allskill_core.arabic_tts.audit_arabic_tts_text().
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from allskill_core.arabic import has_arabic  # noqa: E402
from allskill_core.arabic_tts import audit_arabic_tts_text  # noqa: E402

SKILL_SPEC_GLOBS: Tuple[Tuple[str, str, str | None], ...] = (
    ("ad-studio", "ad-studio/examples/*.json", "schemas/ad-studio.schema.json"),
    ("mapdocs", "mapdocs/examples/*.json", "schemas/mapdocs-story.schema.json"),
    ("mony", "mony/examples/*.json", "schemas/mony-story.schema.json"),
    ("stickman", "stickman/examples/*.json", "schemas/stickman-skit.schema.json"),
    ("parking-tutorial", "parking-tutorial-video-skill/examples/*.json", None),
    ("animated-ad-2d", "2d-animated-ad-creator-skill/examples/*.json", None),
    ("kids-stories", "kids-stories/examples/*/*.json", None),
    ("coloring-story-studio", "coloring-story-studio/examples/*.json", "schemas/coloring-storybook.schema.json"),
)


def _extract_spoken_lines(spec: Dict[str, Any]) -> List[str]:
    lines: List[str] = []
    for key in ("beats", "lines", "scenes"):
        items = spec.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            for field in ("tts", "say", "voiceover", "dialogue", "narration", "text"):
                val = item.get(field)
                if isinstance(val, str) and val.strip() and has_arabic(val):
                    lines.append(val.strip())
                    break
    return lines


def _load_schema(rel_path: str | None) -> Dict[str, Any] | None:
    if not rel_path:
        return None
    p = ROOT / rel_path
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def validate_all(strict_tts: bool = False) -> Dict[str, Any]:
    try:
        import jsonschema  # type: ignore[import-not-found]
    except ImportError:
        jsonschema = None

    results: List[Dict[str, Any]] = []
    errors = 0
    tts_warnings = 0

    for skill, pattern, schema_rel in SKILL_SPEC_GLOBS:
        schema = _load_schema(schema_rel)
        for path in sorted(ROOT.glob(pattern)):
            rel = path.relative_to(ROOT).as_posix()
            rec: Dict[str, Any] = {"skill": skill, "file": rel, "valid": True, "errors": [], "tts_warnings": 0}
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                rec["valid"] = False
                rec["errors"].append(f"JSON syntax error: {exc}")
                errors += 1
                results.append(rec)
                continue

            if not isinstance(data, dict):
                rec["valid"] = False
                rec["errors"].append("Top-level JSON must be an object")
                errors += 1
                results.append(rec)
                continue

            if schema and jsonschema is not None:
                try:
                    jsonschema.validate(instance=data, schema=schema)
                except Exception as exc:
                    msg = str(exc).splitlines()[0]
                    rec["valid"] = False
                    rec["errors"].append(f"Schema: {msg}")
                    errors += 1

            spoken = _extract_spoken_lines(data)
            line_warns = 0
            for ln in spoken:
                audit = audit_arabic_tts_text(ln)
                line_warns += len(audit.get("warnings") or [])
            rec["spoken_lines"] = len(spoken)
            rec["tts_warnings"] = line_warns
            tts_warnings += line_warns
            if strict_tts and line_warns > 0:
                rec["valid"] = False
            results.append(rec)

    return {
        "total": len(results),
        "errors": errors,
        "tts_warnings": tts_warnings,
        "jsonschema_available": jsonschema is not None,
        "results": results,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="output JSON report")
    ap.add_argument("--strict-tts", action="store_true", help="return non-zero when TTS warnings exist")
    args = ap.parse_args()
    report = validate_all(strict_tts=args.strict_tts)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Validated {report['total']} spec(s) | schema errors: {report['errors']} | TTS advisories: {report['tts_warnings']}")
        for r in report["results"]:
            if not r["valid"] or r["tts_warnings"] > 0:
                tag = "FAIL" if not r["valid"] else "NOTE"
                detail = "; ".join(r["errors"]) if r["errors"] else f"{r['tts_warnings']} TTS advisory(ies) across {r.get('spoken_lines', 0)} line(s)"
                print(f"  [{tag}] {r['file']} -> {detail}")
    failed = report["errors"] > 0 or (args.strict_tts and report["tts_warnings"] > 0)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
