"""Lightweight Creative Showcase Studio: scans and serves all produced projects grouped by skill."""
from __future__ import annotations

import os
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

STUDIO_DIR = Path(__file__).resolve().parent
ROOT_DIR = STUDIO_DIR.parent
POSTS_FILE = STUDIO_DIR / "posts.json"


def _load_posts() -> dict[str, str]:
    if not POSTS_FILE.exists():
        return {}
    try:
        data = json.loads(POSTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _save_posts(posts: dict[str, str]) -> None:
    _atomic_write_json(POSTS_FILE, posts)


def _skill_out_dirs(skill: dict[str, Any]) -> list[Path]:
    dirs = skill.get("out_dirs")
    if dirs:
        return list(dirs)
    return [skill["out_dir"]]


def _resolve_facebook_post(skill: dict[str, Any], slug: str, title: str, posts_map: dict[str, str]) -> str:
    key = f"{skill['id']}/{slug}"
    if key in posts_map and posts_map[key].strip():
        return posts_map[key].strip()
    # Check optional post.txt inside the project output folder
    for out_dir in _skill_out_dirs(skill):
        post_txt = out_dir / slug / "post.txt"
        if post_txt.exists():
            return post_txt.read_text(encoding="utf-8", errors="ignore").strip()
    return f"{title}\n\nشاهد العمل كاملاً وشاركنا رأيك في التعليقات!"

SKILLS: list[dict[str, Any]] = [
    {
        "id": "ad-studio",
        "name": "استوديو الإعلانات والبوسترات",
        "short": "الإعلانات",
        "subtitle": "بوسترات وبانرات إعلانية تجارية بمقاسات السوشيال ميديا",
        "out_dir": ROOT_DIR / "ad-studio" / "out",
        "spec_dirs": [ROOT_DIR / "ad-studio" / "examples"],
        "kind": "image",
    },
    {
        "id": "mapdocs",
        "name": "الوثائقيات بالخرائط التفاعلية",
        "short": "الوثائقيات",
        "subtitle": "فيديوهات وثائقية عمودية بالخرائط والمسارات الجغرافية",
        "out_dir": ROOT_DIR / "mapdocs" / "out",
        "spec_dirs": [ROOT_DIR / "mapdocs" / "examples"],
        "kind": "video",
    },
    {
        "id": "mony",
        "name": "فيديوهات الوعي المالي",
        "short": "الوعي المالي",
        "subtitle": "فيديوهات ستيك مان تعليمية عن الادخار والعادات المالية",
        "out_dir": ROOT_DIR / "mony" / "out",
        "spec_dirs": [ROOT_DIR / "mony" / "examples"],
        "kind": "video",
    },
    {
        "id": "stickman",
        "name": "اسكتشات الكوميديا السريعة",
        "short": "الكوميديا",
        "subtitle": "مقاطع ستيك مان كوميدية قصيرة للريلز والتيك توك",
        "out_dir": ROOT_DIR / "stickman" / "out",
        "spec_dirs": [ROOT_DIR / "stickman" / "examples", ROOT_DIR / "stickman" / "skits"],
        "kind": "video",
    },
    {
        "id": "kids-stories",
        "name": "قصص وفيديوهات الأطفال",
        "short": "قصص الأطفال",
        "subtitle": "حكايات عربية متحركة للأطفال بمقاسات يوتيوب وشورتس",
        "out_dir": ROOT_DIR / "kids-stories" / "output",
        "spec_dirs": [ROOT_DIR / "kids-stories" / "examples"],
        "kind": "video",
    },
    {
        "id": "parking-tutorial",
        "name": "دروس ركن السيارة",
        "short": "تعليم الركن",
        "subtitle": "فيديوهات تعليمية عربية بمنظور علوي للخطأ الشائع والطريقة الصحيحة",
        "out_dir": ROOT_DIR / "out",
        "out_dirs": [ROOT_DIR / "parking-tutorial-video-skill" / "out", ROOT_DIR / "out"],
        "shared_out": True,
        "spec_dirs": [ROOT_DIR / "parking-tutorial-video-skill" / "examples"],
        "kind": "video",
    },
    {
        "id": "animated-ad-2d",
        "name": "الإعلانات الكرتونية ثنائية الأبعاد",
        "short": "إعلانات 2D",
        "subtitle": "حزم إنتاج إعلانات 2D عربية وأفلام Storyboard/Animatic متسقة",
        "out_dir": ROOT_DIR / "out",
        "out_dirs": [ROOT_DIR / "2d-animated-ad-creator-skill" / "out", ROOT_DIR / "out"],
        "shared_out": True,
        "spec_dirs": [ROOT_DIR / "2d-animated-ad-creator-skill" / "examples"],
        "kind": "video",
    },
    {
        "id": "coloring-story-studio",
        "name": "استوديو كتب القصص والتلوين للأطفال",
        "short": "كتب التلوين",
        "subtitle": "كتب قصص وتلوين أطفال عربية وإنجليزية قابلة للطباعة (PDF + صفحات عالية الدقة)",
        "out_dir": ROOT_DIR / "coloring-story-studio" / "out",
        "spec_dirs": [ROOT_DIR / "coloring-story-studio" / "examples"],
        "kind": "book",
    },
]

SKILL_MAP = {s["id"]: s for s in SKILLS}

SKIP_DIRS = {"voice-samples", "voice-samples-ep3", "music-samples", "stages", ".voice-cache"}
VIDEO_EXTS = {".mp4", ".mov", ".webm"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
AUDIO_EXTS = {".wav", ".mp3"}
DOC_EXTS = {".pdf", ".zip"}

SIZE_LABELS = {
    "square": "مربع 1:1",
    "portrait": "عمودي 4:5",
    "story": "ستوري 9:16",
    "banner": "بانر 16:9",
}

FALLBACK_TITLES = {
    "al-aulaqi-lab-ad-ar": "إعلان مختبرات العولقي الطبية",
    "dev-services-ad-ar": "إعلان خدمات البرمجة وتطوير الأنظمة",
    "usth-emergency-ad-ar": "إعلان طوارئ مستشفى جامعة العلوم والتكنولوجيا",
    "yemeni-coffee-ad-ar": "إعلان البن اليمني الفاخر",
    "bab-el-mandeb-ar": "لماذا باب المندب أخطر ممر في العالم؟",
    "strait-of-hormuz-ar": "مضيق هرمز — شريان الطاقة العالمي",
    "ottoman-01-ertugrul-osman": "العثمانيون 1 — أرطغرل وعثمان",
    "ottoman-01-kayi-ertugrul": "العثمانيون — قبيلة قايي وأرطغرل",
    "ottoman-02-osman-foundation": "العثمانيون 2 — تأسيس الدولة العثمانية",
    "ottoman-03-bursa-capital": "العثمانيون 3 — بورصة العاصمة الأولى",
    "ottoman-04-crossing-europe": "العثمانيون 4 — العبور إلى أوروبا",
    "emergency-fund-ar": "صندوق الطوارئ المالي",
    "installment-trap-ar": "فخ الأقساط الشهرية",
    "lifestyle-inflation-ar": "تضخّم نمط الحياة مع زيادة الراتب",
    "three-salary-leaks-ar": "3 تسريبات تبتلع راتبك",
    "upgrades-vs-savings-ar": "الكماليات مقابل الادخار",
    "cafe-wifi-ar": "قهوة بخمسين ريال",
    "late-for-work-ar": "التأخر عن العمل",
    "sunday-loan-ar": "سلفة يوم الأحد",
    "arnoub-learns-sharing": "الأرنب الذي تعلّم المشاركة",
    "arnoub-learns-sharing-shorts": "الأرنب الذي تعلّم المشاركة (شورتس)",
    "mishmish-beach-treasure": "مشمش وكنز الشاطئ",
    "reverse-bay-ar": "الركن للخلف في الموقف",
    "forward-bay-ar": "الركن للأمام في الموقف",
    "parallel-park-ar": "الركن الموازي بين سيارتين",
    "yemeni-coffee-2d-ar": "صباحك مع البن اليمني (إعلان 2D)",
    "study-app-2d-ar": "نظّم مذاكرتك بهدوء — تطبيق مسار (إعلان 2D)",
    "arnoub-forest-adventure-ar": "أرنوب وسرّ الفانوس المضيء (كتاب تلوين)",
    "maya-starlight-garden-en": "Maya and the Starlight Garden (Coloring Book)",
}


def _clean_markup(text: str) -> str:
    return re.sub(r"[*^_~]+", "", text).strip()


def _extract_title_from_json(path: Path) -> str | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        if isinstance(data.get("story_config"), dict) and data["story_config"].get("title"):
            return _clean_markup(str(data["story_config"]["title"]))
        if data.get("title"):
            t = data["title"]
            return _clean_markup(" ".join(t) if isinstance(t, list) else str(t))
        if data.get("headline"):
            hl = data["headline"]
            return _clean_markup(" ".join(hl) if isinstance(hl, list) else str(hl))
        if isinstance(data.get("beats"), list) and data["beats"]:
            bt = data["beats"][0].get("title")
            if bt:
                return _clean_markup(" ".join(bt) if isinstance(bt, list) else str(bt))
    except Exception:
        return None
    return None


def _resolve_title(skill: dict[str, Any], slug: str) -> str:
    for sdir in skill["spec_dirs"]:
        if not sdir.exists():
            continue
        direct = sdir / f"{slug}.json"
        if direct.exists():
            t = _extract_title_from_json(direct)
            if t:
                return t
        nested = sdir / slug / "story-ar.json"
        if nested.exists():
            t = _extract_title_from_json(nested)
            if t:
                return t
    if slug in FALLBACK_TITLES:
        return FALLBACK_TITLES[slug]
    return slug.replace("-", " ").replace("_", " ").strip()


def _media_url(skill_id: str, rel_path: str) -> str:
    encoded = "/".join(quote(part) for part in rel_path.split("/"))
    return f"/media/{skill_id}/{encoded}"


def _arabic_asset_label(filename: str, ext: str) -> str:
    stem = Path(filename).stem.lower()
    if stem in SIZE_LABELS:
        return SIZE_LABELS[stem]
    if ext in VIDEO_EXTS:
        if "vertical" in stem or "shorts" in stem or "9x16" in stem:
            return "فيديو عمودي (شورتس 9:16)"
        if "horizontal" in stem or "16x9" in stem:
            return "فيديو أفقي (يوتيوب 16:9)"
        return "الفيديو النهائي"
    if ext in IMAGE_EXTS:
        if "thumbnail" in stem:
            return "الصورة المصغّرة"
        if "still" in stem and "vertical" in stem:
            return "لقطة معاينة عمودية"
        if "still" in stem and "horizontal" in stem:
            return "لقطة معاينة أفقية"
        if "still" in stem:
            return "لقطة معاينة"
        return "صورة التصميم"
    if ext in AUDIO_EXTS:
        if "shorts" in stem:
            return "معاينة الصوت (شورتس)"
        if "elevenlabs" in stem:
            return "معاينة الصوت (ElevenLabs)"
        if "cached" in stem:
            return "ملف الصوت المحفوظ"
        return "معاينة الصوت"
    if ext == ".pdf":
        return "ملف الطباعة (PDF)"
    if ext == ".zip":
        return "حزمة الصفحات عالية الدقة (ZIP)"
    return stem


def _format_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.1f} MB"
    return f"{max(1, round(num_bytes / 1024))} KB"


def _belongs_to_skill_shared_out(skill: dict[str, Any], folder: Path) -> bool:
    if not skill.get("shared_out"):
        return True
    slug = folder.stem if folder.is_file() else folder.name
    if folder.is_dir():
        pack_file = folder / "production-pack.json"
        if pack_file.is_file():
            try:
                meta = json.loads(pack_file.read_text(encoding="utf-8"))
                if meta.get("skill") == skill["id"]:
                    return True
                if meta.get("skill"):
                    return False
            except Exception:
                pass
    for sdir in skill["spec_dirs"]:
        if (sdir / f"{slug}.json").is_file():
            return True
    return False


def _scan_skill_projects(skill: dict[str, Any], posts_map: dict[str, str]) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    for out_dir in _skill_out_dirs(skill):
        if not out_dir.exists():
            continue
        is_shared_root = bool(skill.get("shared_out")) and out_dir == ROOT_DIR / "out"

        # 1) Subfolder projects (standard --pack / folder output)
        for child in sorted(out_dir.iterdir()):
            if child.is_dir():
                if child.name in SKIP_DIRS or child.name.startswith("."):
                    continue
                if is_shared_root and not _belongs_to_skill_shared_out(skill, child):
                    continue
                if child.name in seen_slugs:
                    continue
                videos: list[dict[str, Any]] = []
                images: list[dict[str, Any]] = []
                audios: list[dict[str, Any]] = []
                documents: list[dict[str, Any]] = []
                latest_mtime = 0.0

                candidate_files = sorted(child.iterdir())
                if skill["id"] == "coloring-story-studio" and (child / "pages").is_dir():
                    candidate_files.extend(sorted((child / "pages").iterdir()))

                for f in candidate_files:
                    if not f.is_file():
                        continue
                    ext = f.suffix.lower()
                    if ext not in VIDEO_EXTS | IMAGE_EXTS | AUDIO_EXTS | DOC_EXTS:
                        continue
                    # Skip temporary debug stills if a final video exists
                    if f.name.startswith("check") and ext in IMAGE_EXTS:
                        continue
                    stat = f.stat()
                    latest_mtime = max(latest_mtime, stat.st_mtime)
                    rel = f.relative_to(out_dir).as_posix()
                    item = {
                        "name": f.name,
                        "label": _arabic_asset_label(f.name, ext),
                        "url": _media_url(skill["id"], rel),
                        "size": _format_size(stat.st_size),
                        "bytes": stat.st_size,
                    }
                    if ext in VIDEO_EXTS:
                        videos.append(item)
                    elif ext in IMAGE_EXTS:
                        images.append(item)
                    elif ext in AUDIO_EXTS:
                        audios.append(item)
                    elif ext in DOC_EXTS:
                        documents.append(item)

                if not (videos or images or documents):
                    continue

                seen_slugs.add(child.name)
                # Pick best primary asset & thumbnail
                primary_type = "video" if videos else ("book" if skill["kind"] == "book" else "image")
                # For ad-studio, prefer square -> portrait -> first image
                images.sort(key=lambda x: {"square": 0, "portrait": 1, "story": 2, "banner": 3}.get(Path(x["name"]).stem.lower(), 9))
                thumb_url = ""
                for img in images:
                    if "thumbnail" in img["name"].lower() or Path(img["name"]).stem.lower() == "sheet":
                        thumb_url = img["url"]
                        break
                if not thumb_url and images:
                    thumb_url = images[0]["url"]

                title = _resolve_title(skill, child.name)
                projects.append(
                    {
                        "id": f"{skill['id']}/{child.name}",
                        "slug": child.name,
                        "skill_id": skill["id"],
                        "title": title,
                        "facebook_post": _resolve_facebook_post(skill, child.name, title, posts_map),
                        "type": primary_type,
                        "thumbnail": thumb_url,
                        "primary_url": videos[0]["url"] if videos else (images[0]["url"] if images else documents[0]["url"]),
                        "videos": videos,
                        "images": images,
                        "audios": audios,
                        "documents": documents,
                        "updated_at": datetime.fromtimestamp(latest_mtime).strftime("%Y-%m-%d"),
                        "mtime": latest_mtime,
                    }
                )

            # 2) Loose finished MP4 files directly inside out/ (e.g. stickman/out/cafe-wifi-ar.mp4)
            elif child.is_file() and child.suffix.lower() in VIDEO_EXTS:
                if is_shared_root and not _belongs_to_skill_shared_out(skill, child):
                    continue
                if child.stem in seen_slugs:
                    continue
                seen_slugs.add(child.stem)
                stat = child.stat()
                rel = child.relative_to(out_dir).as_posix()
                vid = {
                    "name": child.name,
                    "label": "الفيديو النهائي",
                    "url": _media_url(skill["id"], rel),
                    "size": _format_size(stat.st_size),
                    "bytes": stat.st_size,
                }
                title = _resolve_title(skill, child.stem)
                projects.append(
                    {
                        "id": f"{skill['id']}/{child.stem}",
                        "slug": child.stem,
                        "skill_id": skill["id"],
                        "title": title,
                        "facebook_post": _resolve_facebook_post(skill, child.stem, title, posts_map),
                        "type": "video",
                        "thumbnail": "",
                        "primary_url": vid["url"],
                        "videos": [vid],
                        "images": [],
                        "audios": [],
                        "updated_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d"),
                        "mtime": stat.st_mtime,
                    }
                )

    projects.sort(key=lambda p: p["mtime"], reverse=True)
    return projects


app = FastAPI(title="استوديو الأعمال المنتجة")


class PostUpdateRequest(BaseModel):
    text: str


@app.get("/api/gallery")
def get_gallery() -> dict[str, Any]:
    posts_map = _load_posts()
    sections = []
    total = 0
    for skill in SKILLS:
        projs = _scan_skill_projects(skill, posts_map)
        total += len(projs)
        sections.append(
            {
                "id": skill["id"],
                "name": skill["name"],
                "short": skill["short"],
                "subtitle": skill["subtitle"],
                "kind": skill["kind"],
                "count": len(projs),
                "projects": projs,
            }
        )
    return {"total": total, "skills": sections}


@app.put("/api/posts/{skill_id}/{slug}")
def save_post(skill_id: str, slug: str, req: PostUpdateRequest) -> dict[str, Any]:
    if skill_id not in SKILL_MAP:
        raise HTTPException(status_code=404, detail="Skill not found")
    if not slug or ".." in slug or "/" in slug or "\\" in slug:
        raise HTTPException(status_code=400, detail="Invalid project slug")
    posts = _load_posts()
    posts[f"{skill_id}/{slug}"] = req.text.strip()
    _save_posts(posts)
    return {"saved": True, "text": req.text.strip()}


@app.get("/media/{skill_id}/{file_path:path}")
def serve_media(skill_id: str, file_path: str) -> FileResponse:
    skill = SKILL_MAP.get(skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    for out_dir in _skill_out_dirs(skill):
        base = out_dir.resolve()
        target = (base / file_path).resolve()
        if not target.is_relative_to(base):
            continue
        if target.is_file():
            if skill.get("shared_out") and out_dir == ROOT_DIR / "out":
                top = Path(file_path).parts[0] if Path(file_path).parts else ""
                if not top or not _belongs_to_skill_shared_out(skill, base / top):
                    continue
            return FileResponse(str(target))
    raise HTTPException(status_code=404, detail="File not found")


@app.get("/api/engines")
def get_engines() -> dict[str, Any]:
    motion_dir = ROOT_DIR / "motion-engine"
    motion_ready = (motion_dir / "render.mjs").is_file() and (motion_dir / "node_modules").is_dir()
    return {
        "engines": [
            {"id": "pillow", "name": "Python / Pillow (خفيف وسريع)", "ready": True, "license": "MIT/HPND"},
            {"id": "motion", "name": "Revideo Motion Graphics (Canvas2D + HarfBuzz RTL)", "ready": motion_ready, "license": "MIT"},
        ]
    }


class TTSAuditRequest(BaseModel):
    text: str


@app.post("/api/tts-audit")
def tts_audit(req: TTSAuditRequest) -> dict[str, Any]:
    from allskill_core.arabic_tts import audit_arabic_tts_text, prepare_arabic_speech
    return {
        "audit": audit_arabic_tts_text(req.text),
        "prepared": prepare_arabic_speech(req.text),
    }


@app.get("/api/pronunciation")
def get_pronunciation() -> dict[str, Any]:
    p = ROOT_DIR / "pronunciation_ar.json"
    if not p.is_file():
        return {"entries": {}}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        entries = {str(k): str(v) for k, v in raw.items() if not str(k).startswith("_")} if isinstance(raw, dict) else {}
        return {"entries": entries}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Invalid pronunciation_ar.json: {exc}") from exc


class PronunciationUpdateRequest(BaseModel):
    entries: dict[str, str]


@app.put("/api/pronunciation")
def save_pronunciation(req: PronunciationUpdateRequest) -> dict[str, Any]:
    p = ROOT_DIR / "pronunciation_ar.json"
    preserved_meta: dict[str, Any] = {}
    if p.is_file():
        try:
            existing = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(existing, dict):
                preserved_meta = {str(k): v for k, v in existing.items() if str(k).startswith("_")}
        except Exception:
            preserved_meta = {}
    clean = {str(k).strip(): str(v).strip() for k, v in req.entries.items() if str(k).strip() and str(v).strip() and not str(k).strip().startswith("_")}
    merged: dict[str, Any] = {**preserved_meta, **clean}
    _atomic_write_json(p, merged)
    return {"saved": True, "count": len(clean)}


@app.get("/api/doctor")
def get_doctor() -> dict[str, Any]:
    import sys

    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))
    from scripts.doctor import collect_diagnostics

    return collect_diagnostics()


@app.get("/api/gallery/export")
def export_gallery_json() -> dict[str, Any]:
    data = get_gallery()
    data["exported_at"] = datetime.now().isoformat(timespec="seconds")
    return data


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((STUDIO_DIR / "index.html").read_text(encoding="utf-8"))
