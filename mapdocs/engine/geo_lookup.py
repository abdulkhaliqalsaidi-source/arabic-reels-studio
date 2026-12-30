"""Offline Arabic & English geographic coordinate resolver for MapDocs.

Allows writing human-readable place names in MapDocs JSON specs:
  - cam: {"place": "باب المندب", "zoom": 10}
  - pins: ["عدن", {"place": "مضيق هرمز", "color": "red"}]
  - routes: [{"points": ["السويس", "باب المندب", "عدن", "مضيق هرمز"], "color": "gold"}]
  - measure: {"from": "باب المندب", "to": "جيبوتي", "label": "29 كم"}
"""

from __future__ import annotations

import copy
from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

_DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "cities_ar.json"
_AR_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_PREFIXES = ("مضيق ", "قناة ", "مدينة ", "ميناء ", "جزيرة ", "خليج ", "محافظة ")


def normalize_place_key(text: str) -> str:
    s = _AR_DIACRITICS.sub("", str(text or "")).strip().lower()
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    s = s.replace("ة", "ه").replace("ى", "ي")
    s = re.sub(r"[-_/.,]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


@lru_cache(maxsize=1)
def load_places_index() -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
    if not _DATA_FILE.is_file():
        return {}, []
    raw = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    places = raw.get("places", []) if isinstance(raw, dict) else []
    index: Dict[str, Dict[str, Any]] = {}
    for entry in places:
        if not isinstance(entry, dict) or "lon" not in entry or "lat" not in entry:
            continue
        names = [entry.get("name_ar", ""), entry.get("name_en", ""), *(entry.get("aliases") or [])]
        for nm in names:
            k = normalize_place_key(nm)
            if not k:
                continue
            index.setdefault(k, entry)
            if k.startswith("ال") and len(k) > 3:
                index.setdefault(k[2:], entry)
            for pref in _PREFIXES:
                npref = normalize_place_key(pref)
                if k.startswith(npref + " "):
                    index.setdefault(k[len(npref) + 1:], entry)
    return index, places


def resolve_place(name_or_coords: Any) -> Optional[Tuple[float, float]]:
    """Resolve a place name string or [lon, lat] pair into (lon, lat)."""
    if isinstance(name_or_coords, (list, tuple)) and len(name_or_coords) >= 2:
        try:
            return float(name_or_coords[0]), float(name_or_coords[1])
        except (TypeError, ValueError):
            return None
    if isinstance(name_or_coords, dict):
        if "lon" in name_or_coords and "lat" in name_or_coords:
            return float(name_or_coords["lon"]), float(name_or_coords["lat"])
        if "place" in name_or_coords:
            return resolve_place(name_or_coords["place"])
        return None
    if not isinstance(name_or_coords, str) or not name_or_coords.strip():
        return None

    index, _ = load_places_index()
    key = normalize_place_key(name_or_coords)
    hit = index.get(key)
    if hit is None and key.startswith("ال") and len(key) > 3:
        hit = index.get(key[2:])
    if hit is None:
        for pref in _PREFIXES:
            npref = normalize_place_key(pref)
            if key.startswith(npref + " "):
                hit = index.get(key[len(npref) + 1:])
                if hit is not None:
                    break
    if hit is None:
        return None
    return float(hit["lon"]), float(hit["lat"])


def find_places_in_text(text: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Scan Arabic/English topic prose for known places in mention order."""
    norm_text = f" {normalize_place_key(text)} "
    _, places = load_places_index()
    matches: List[Tuple[int, Dict[str, Any]]] = []
    seen = set()
    for entry in places:
        canon = entry.get("name_ar") or entry.get("name_en")
        if not canon or canon in seen:
            continue
        candidates = [entry.get("name_ar", ""), entry.get("name_en", ""), *(entry.get("aliases") or [])]
        best_pos = -1
        for cand in candidates:
            nk = normalize_place_key(cand)
            if len(nk) < 3:
                continue
            pos = norm_text.find(f" {nk} ")
            if pos != -1 and (best_pos == -1 or pos < best_pos):
                best_pos = pos
        if best_pos != -1:
            seen.add(canon)
            matches.append((best_pos, entry))
    matches.sort(key=lambda pair: pair[0])
    return [entry for _, entry in matches[:limit]]


def resolve_beat_places(beat: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of a MapDocs beat with any string/place names resolved to lon/lat."""
    out = copy.deepcopy(beat)

    # 1) cam.place -> cam.lon / cam.lat
    cam = out.get("cam")
    if isinstance(cam, dict) and cam.get("place"):
        coords = resolve_place(cam["place"])
        if coords is not None:
            cam.setdefault("lon", coords[0])
            cam.setdefault("lat", coords[1])

    # 2) pins: string "عدن" or {"place": "عدن", ...}
    if isinstance(out.get("pins"), list):
        resolved_pins = []
        for pin in out["pins"]:
            if isinstance(pin, str):
                coords = resolve_place(pin)
                if coords is not None:
                    resolved_pins.append({"lon": coords[0], "lat": coords[1], "label": pin, "color": "gold", "pulse": True})
            elif isinstance(pin, dict):
                p = dict(pin)
                if ("lon" not in p or "lat" not in p) and p.get("place"):
                    coords = resolve_place(p["place"])
                    if coords is not None:
                        p["lon"], p["lat"] = coords
                        p.setdefault("label", str(p["place"]))
                if "lon" in p and "lat" in p:
                    resolved_pins.append(p)
        out["pins"] = resolved_pins

    # 3) routes[].points: mix of [lon, lat] and place name strings
    if isinstance(out.get("routes"), list):
        resolved_routes = []
        for rt in out["routes"]:
            if not isinstance(rt, dict):
                continue
            r = dict(rt)
            pts = []
            for pt in r.get("points") or []:
                coords = resolve_place(pt)
                if coords is not None:
                    pts.append([coords[0], coords[1]])
            if len(pts) >= 2:
                r["points"] = pts
                resolved_routes.append(r)
        out["routes"] = resolved_routes

    # 4) measure.from / measure.to
    meas = out.get("measure")
    if isinstance(meas, dict):
        m = dict(meas)
        f_coords = resolve_place(m.get("from"))
        t_coords = resolve_place(m.get("to"))
        if f_coords is not None:
            m["from"] = [f_coords[0], f_coords[1]]
        if t_coords is not None:
            m["to"] = [t_coords[0], t_coords[1]]
        out["measure"] = m

    # 5) zones[].place / zones[].center / polygon string points
    if isinstance(out.get("zones"), list):
        resolved_zones = []
        for zn in out["zones"]:
            if not isinstance(zn, dict):
                continue
            z = dict(zn)
            if z.get("place") and "center" not in z:
                coords = resolve_place(z["place"])
                if coords is not None:
                    z["center"] = [coords[0], coords[1]]
                    z.setdefault("label", str(z["place"]))
            elif isinstance(z.get("center"), str):
                coords = resolve_place(z["center"])
                if coords is not None:
                    z["center"] = [coords[0], coords[1]]
            if isinstance(z.get("points"), list):
                z["points"] = [
                    [c[0], c[1]] for pt in z["points"] if (c := resolve_place(pt)) is not None
                ]
            resolved_zones.append(z)
        out["zones"] = resolved_zones

    return out
