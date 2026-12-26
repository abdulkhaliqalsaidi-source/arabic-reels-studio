"""Safe JSON helpers shared by skill loaders and project files."""

import json
import os
import tempfile
from copy import deepcopy

from .errors import ValidationError


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            return json.load(stream)
    except OSError:
        raise
    except json.JSONDecodeError as exc:
        raise ValidationError("Invalid JSON in %s at line %s column %s: %s" %
                              (path, exc.lineno, exc.colno, exc.msg)) from exc


def write_json_atomic(path, value, indent=2):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=indent)
            stream.write("\n")
        os.replace(temp_path, path)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def deep_merge(base, update):
    """Return a copy of base recursively merged with mapping values from update."""
    result = deepcopy(base)
    for key, value in (update or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result
