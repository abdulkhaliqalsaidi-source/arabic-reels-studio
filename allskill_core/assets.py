"""Safe local asset registration and reproducible manifests."""

import hashlib
import json
import mimetypes
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .errors import ValidationError


@dataclass
class AssetRecord:
    id: str
    path: str
    kind: str
    size_bytes: int
    sha256: str
    mime_type: str
    license: str = "unspecified"
    source: Optional[str] = None
    metadata: Dict[str, object] = field(default_factory=dict)


class AssetManager:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.assets: Dict[str, AssetRecord] = {}

    def _resolve(self, path: str) -> Path:
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ValidationError("Asset path is outside the project root") from exc
        return resolved

    def add(self, path: str, kind: Optional[str] = None, license: str = "unspecified",
            source: Optional[str] = None, metadata: Optional[Dict[str, object]] = None) -> AssetRecord:
        resolved = self._resolve(path)
        if not resolved.is_file():
            raise ValidationError("Asset file does not exist: %s" % path)
        digest = hashlib.sha256()
        with resolved.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        relative = resolved.relative_to(self.root).as_posix()
        mime_type = mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
        inferred_kind = kind or (mime_type.split("/", 1)[0] if "/" in mime_type else "file")
        asset_id = digest.hexdigest()[:20]
        record = AssetRecord(
            id=asset_id, path=relative, kind=inferred_kind, size_bytes=resolved.stat().st_size,
            sha256=digest.hexdigest(), mime_type=mime_type, license=license,
            source=source, metadata=dict(metadata or {}),
        )
        self.assets[asset_id] = record
        return record

    def check(self, paths: Iterable[str]) -> List[str]:
        errors = []
        for path in paths:
            try:
                resolved = self._resolve(path)
                if not resolved.is_file():
                    errors.append("missing asset: %s" % path)
                elif resolved.stat().st_size == 0:
                    errors.append("empty asset: %s" % path)
            except ValidationError as exc:
                errors.append("%s: %s" % (path, exc))
        return errors

    def manifest(self) -> Dict[str, object]:
        return {"schema_version": "1.0", "assets": [asdict(item) for item in sorted(self.assets.values(), key=lambda a: a.path)]}

    def write_manifest(self, path: str) -> None:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + ".tmp")
        temp.write_text(json.dumps(self.manifest(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(str(temp), str(target))
