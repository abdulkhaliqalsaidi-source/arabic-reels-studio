#!/usr/bin/env python3
"""Idea-to-Video CLI: turn a single Arabic/English topic sentence into a validated skill JSON spec (and optional rendered MP4 + Publish Pack).

Usage:
  python scripts/idea_to_video.py --skill mony --topic "لماذا يبتلع التضخم راتبك وكيف تحمي مدخراتك"
  python scripts/idea_to_video.py --skill mapdocs --topic "رحلة التجارة بين قناة السويس وباب المندب ومضيق هرمز" --render --engine motion
  python scripts/idea_to_video.py --skill stickman --topic "صديقك الذي يستلف ويختفي يوم الراتب" --provider openrouter
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from allskill_core.arabic_tts import audit_arabic_tts_text  # noqa: E402
from allskill_core.io import write_json_atomic  # noqa: E402
from allskill_core.schema_validation import skill_schema_path, validate_skill_document  # noqa: E402

SUPPORTED_SKILLS = (
    "mony",
    "mapdocs",
    "stickman",
    "parking-tutorial",
    "animated-ad-2d",
    "ad-studio",
    "kids-stories",
)


def _slugify(topic: str, skill: str) -> str:
    ascii_part = re.sub(r"[^a-zA-Z0-9]+", "-", topic).strip("-").lower()[:28]
    short_hash = hashlib.sha1(topic.encode("utf-8")).hexdigest()[:6]
    return f"{skill}-{ascii_part}-{short_hash}" if ascii_part else f"{skill}-idea-{short_hash}"


def _short_headline(topic: str, max_words: int = 6) -> str:
    words = [w for w in re.split(r"\s+", topic.strip()) if w]
    return " ".join(words[:max_words]) if words else "فكرة جديدة"


def _build_offline_spec(
    skill: str,
    topic: str,
    *,
    voice: str = "free",
    theme: Optional[str] = None,
    handle: str = "@yourbrand",
) -> Dict[str, Any]:
    clean_topic = topic.strip()
    short_title = _short_headline(clean_topic, 5)
    is_ar = any("\u0600" <= ch <= "\u06ff" for ch in clean_topic)
    lang = "ar" if is_ar else "en"

    if skill == "mony":
        return {
            "title": clean_topic,
            "lang": lang,
            "stage": "bank",
            "theme": theme or "blueprint",
            "music": "calm",
            "voice": voice,
            "captions": True,
            "karaoke": True,
            "handle": handle,
            "endcard": True,
            "beats": [
                {
                    "dur": 3.8,
                    "tag": "وعي مالي" if is_ar else "MONEY INSIGHT",
                    "title": [f"*{short_title}*"],
                    "say": f"هل فكّرت يوماً في {clean_topic}؟" if is_ar else f"Have you ever thought about {clean_topic}?",
                    "left": {"pose": "think", "expr": "worried", "sign": "مستهلك" if is_ar else "SPENDER", "props": {"bills": 4}},
                    "right": {"pose": "stand", "expr": "confident", "sign": "مدّخر" if is_ar else "SAVER", "props": {"jar": 0.35}},
                    "cam": {"zoom": 1.04, "focus": "center"},
                    "transition": "fade",
                },
                {
                    "dur": 4.2,
                    "label": "الفرق في العادة اليومية" if is_ar else "THE DAILY HABIT",
                    "say": "أغلب الناس ينفقون أولاً ثم يبحثون عمّا يتبقى، فتتراكم الفواتير بسرعة." if is_ar else "Most people spend first and save what is left, so bills pile up fast.",
                    "left": {"pose": "sad", "expr": "sad", "flow": "spend", "props": {"bills": 8, "bags": 3, "debt": 0.6}},
                    "right": {"pose": "give", "expr": "confident", "flow": "save", "props": {"jar": 0.72, "pile": 4}},
                    "cam": {"zoom": 1.08, "focus": "left"},
                    "transition": "whip_pan",
                },
                {
                    "dur": 4.4,
                    "label": "قوة التراكم المستمر" if is_ar else "COMPOUND GROWTH",
                    "badge": "+35%" if not is_ar else "ادّخار ذكي",
                    "say": "أما من يدفع لنفسه أولاً، فيبني حاجز أمان ينمو شهراً بعد شهر." if is_ar else "Paying yourself first builds a safety cushion that grows every single month.",
                    "left": {"pose": "sad", "expr": "worried", "flow": "none", "props": {"debt": 0.9}},
                    "right": {"pose": "cheer", "expr": "happy", "flow": "harvest", "props": {"jar": 1.0, "tree": 0.85, "fruit": 0.9, "bars": 5, "chart": 0.9}},
                    "cam": {"zoom": 1.1, "focus": "right"},
                    "transition": "zoom_through",
                },
                {
                    "dur": 4.0,
                    "tag": "القاعدة الذهبية" if is_ar else "GOLDEN RULE",
                    "title": ["ابدأ اليوم ^بخطوة صغيرة^"] if is_ar else ["START ^SMALL^ TODAY"],
                    "say": f"تذكّر دائماً: قرار واحد ذكي اليوم يغيّر مستقبلك المالي غداً." if is_ar else "Remember: one smart decision today transforms your financial tomorrow.",
                    "left": {"show": False},
                    "right": {"x": 540, "pose": "cheer", "expr": "happy", "flow": "save", "props": {"jar": 1.0, "bars": 6, "chart": 1.0}},
                    "cam": {"zoom": 1.02, "focus": "center"},
                    "transition": "fade",
                },
            ],
        }

    if skill == "mapdocs":
        sys.path.insert(0, str(ROOT / "mapdocs" / "engine"))
        import geo_lookup  # noqa: E402

        found = geo_lookup.find_places_in_text(clean_topic, limit=4)
        if not found:
            defaults = ["قناة السويس", "باب المندب", "مضيق هرمز"]
            found = []
            idx_map, _ = geo_lookup.load_places_index()
            for nm in defaults:
                ent = idx_map.get(geo_lookup.normalize_place_key(nm))
                if ent:
                    found.append(ent)

        p0 = found[0]
        p1 = found[1] if len(found) > 1 else p0
        p2 = found[2] if len(found) > 2 else p1
        route_pts = [[p["lon"], p["lat"]] for p in found] if len(found) >= 2 else [[p0["lon"], p0["lat"]], [p0["lon"] + 6.0, p0["lat"] - 3.5]]
        pins_all = [{"lon": p["lon"], "lat": p["lat"], "label": p["name_ar"] if is_ar else p["name_en"], "color": "gold" if i == 0 else "cyan", "pulse": True} for i, p in enumerate(found)]

        return {
            "title": clean_topic,
            "lang": lang,
            "theme": theme or "satellite",
            "music": "documentary",
            "voice": voice,
            "captions": True,
            "end_tag": "وثائقيات الخرائط" if is_ar else "MAP DOCUMENTARY",
            "end_text": "تابع للمزيد من التحليلات" if is_ar else "FOLLOW FOR MORE",
            "beats": [
                {
                    "dur": 4.2,
                    "tag": "تحليل جغرافي" if is_ar else "GEO ANALYSIS",
                    "title": [f"*{short_title}*"],
                    "label": p0["name_ar"] if is_ar else p0["name_en"],
                    "say": f"لماذا تُعدّ قضية {clean_topic} نقطة تحوّل حقيقية على الخريطة؟" if is_ar else f"Why does {clean_topic} reshape the map?",
                    "cam": {"lon": p0["lon"], "lat": p0["lat"], "zoom": 5.2, "drift": 0.05},
                    "pins": [pins_all[0]],
                },
                {
                    "dur": 4.6,
                    "label": p1["name_ar"] if is_ar else p1["name_en"],
                    "say": f"عند الانتقال نحو {p1['name_ar']} تتضح أهمية المسار الاستراتيجي الذي يربط المنطقة." if is_ar else f"Moving toward {p1['name_en']} reveals the vital corridor connecting the region.",
                    "cam": {"lon": p1["lon"], "lat": p1["lat"], "zoom": 7.5, "drift": 0.06},
                    "pins": pins_all[:2],
                    "routes": [{"points": route_pts, "color": "gold", "width": 7, "draw_sec": 1.6}],
                },
                {
                    "dur": 4.5,
                    "label": p2["name_ar"] if is_ar else p2["name_en"],
                    "say": "هذا الترابط الجغرافي يجعل أي تغيّر هنا ينعكس فوراً على التجارة والطاقة عالمياً." if is_ar else "This geographic link means any shift here ripples across global trade immediately.",
                    "cam": {"lon": p2["lon"], "lat": p2["lat"], "zoom": 6.4, "drift": 0.05},
                    "pins": pins_all,
                    "routes": [{"points": route_pts, "color": "cyan", "width": 6, "keep": True}],
                    "stat": {
                        "value": 30,
                        "suffix": "%",
                        "label": "أهمية استراتيجية للممر" if is_ar else "STRATEGIC SHARE",
                        "sub": clean_topic[:42],
                        "color": "gold",
                    },
                },
            ],
        }

    if skill == "stickman":
        return {
            "title": clean_topic,
            "lang": lang,
            "scene": "cafe",
            "sign": short_title,
            "voice": voice,
            "music": "comedy",
            "handle": handle,
            "endcard": True,
            "karaoke": True,
            "cast": {
                "a": {"shirt": "#e67e22", "pants": "#2c3e50", "x": 300, "facing": 1, "prop": "coffee"},
                "b": {"shirt": "#2e86de", "pants": "#1b2631", "x": 780, "facing": -1, "prop": "phone"},
            },
            "lines": [
                {"who": "a", "say": f"اسمع يا صاحبي، سمعت عن {clean_topic}؟" if is_ar else f"Hey buddy, did you hear about {clean_topic}?", "face": "think", "pose": "point", "shot": "wide"},
                {"who": "b", "say": "طبعاً! أنا عندي خطة عبقرية مستحيل تفشل!" if is_ar else "Of course! I have a genius plan that cannot fail!", "face": "smug", "pose": "up", "shot": "medium", "focus": "b"},
                {"who": "a", "say": "آخر مرة قلت خطة عبقرية جلسنا نسدّدها ستة أشهر!" if is_ar else "Last time you said genius plan, we paid for it for six months!", "face": "angry", "pose": "hips", "shot": "close", "focus": "a", "mark": "!"},
                {"who": "b", "say": "هالمرة *مختلفة* تماماً... صدّقني!" if is_ar else "This time is *totally* different... trust me!", "face": "happy", "pose": "shrug", "shot": "close", "focus": "b", "shake": True, "mark": "sweat"},
                {"who": "a", "say": "يا رب صبرك... اطلب لي قهوة ثانية بسرعة!" if is_ar else "Give me patience... order me another coffee!", "face": "shock", "pose": "facepalm", "shot": "wide", "mark": "!"},
            ],
        }

    if skill == "parking-tutorial":
        method = "reverse_bay"
        if any(k in clean_topic for k in ("موازي", "بين سيارتين", "parallel")):
            method = "parallel"
        elif any(k in clean_topic for k in ("أمام", "امام", "forward")):
            method = "forward_bay"
        return {
            "title": clean_topic,
            "lang": lang,
            "method": method,
            "voice": voice,
            "music": "calm",
            "handle": handle,
            "endcard": True,
            "wrong": {"mistake": "early", "say": "الخطأ الأشهر هو لفّ المقود مبكراً قبل محاذاة المرآة." if is_ar else "The most common mistake is steering too early before mirror alignment."},
            "tips": {
                "intro": f"في هذا الدرس السريع نتعلّم: {clean_topic}." if is_ar else f"In this quick lesson we master: {clean_topic}.",
                "done": "ممتاز! ركن متوازن وهادئ من المحاولة الأولى." if is_ar else "Perfect! Balanced parking on the very first try.",
            },
        }

    if skill == "animated-ad-2d":
        return {
            "name": _slugify(clean_topic, skill),
            "title": clean_topic,
            "lang": lang,
            "brand_name": handle.lstrip("@") or "علامتك",
            "product": {
                "name": short_title,
                "description": clean_topic,
                "offer": "جرّبه اليوم" if is_ar else "Try it today",
            },
            "character": {
                "name": "سالم" if is_ar else "Sam",
                "gender": "male",
                "struggle": f"يبحث عن حل عملي لمشكلة {clean_topic}" if is_ar else f"Needs a real solution for {clean_topic}",
            },
            "audience": "الجمهور العربي على السوشيال ميديا" if is_ar else "Social media audience",
            "framework": "bad_day_good_day",
            "duration": 30,
            "aspect": "9:16",
            "style": "flat_vector",
            "voice": voice,
            "music": "upbeat",
            "cta": "اطلب الآن" if is_ar else "Order Now",
            "handle": handle,
            "endcard": True,
            "scenes": [
                {"role": "hook", "title": short_title, "say": f"تتعب كل يوم بسبب {clean_topic}؟" if is_ar else f"Tired of struggling with {clean_topic}?", "on_screen": short_title, "duration": 3.8},
                {"role": "problem", "title": "المشكلة" if is_ar else "The Problem", "say": "الحلول العشوائية تضيّع وقتك وجهدك بلا نتيجة واضحة." if is_ar else "Random workarounds waste your time without clear results.", "on_screen": "وقت وجهد ضائع" if is_ar else "Wasted time", "duration": 4.2},
                {"role": "solution", "title": "الحل الذكي" if is_ar else "Smart Solution", "say": f"مع {short_title} تنجز كل شيء بوضوح وسرعة ومن أول مرة." if is_ar else f"With {short_title} you get it right fast from day one.", "on_screen": "نتيجة فورية" if is_ar else "Instant results", "duration": 4.5},
                {"role": "cta", "title": "ابدأ الآن" if is_ar else "Start Now", "say": "اضغط الرابط الآن وابدأ تجربتك اليوم." if is_ar else "Tap the link now and start today.", "on_screen": "اطلب الآن" if is_ar else "Order Now", "duration": 3.5},
            ],
        }

    if skill == "ad-studio":
        return {
            "name": _slugify(clean_topic, skill),
            "lang": lang,
            "theme": theme or "dark_gold",
            "brand_name": handle.lstrip("@") or "علامتك التجارية",
            "eyebrow": "عرض حصري" if is_ar else "EXCLUSIVE OFFER",
            "headline": [short_title],
            "subheadline": clean_topic,
            "badge": "الأكثر طلباً" if is_ar else "BEST SELLER",
            "features": (
                ["جودة مضمونة وسرعة تنفيذ", "تصميم عصري يناسب جمهورك", "دعم مباشر على مدار الساعة"]
                if is_ar else
                ["Guaranteed quality & fast delivery", "Modern look tailored to your brand", "Direct 24/7 customer support"]
            ),
            "cta": "تواصل معنا الآن" if is_ar else "Contact Us Now",
            "contact": handle,
            "scenes": [
                {"role": "hook", "title": short_title, "subtitle": clean_topic, "duration": 3.2, "camera": "zoom_in"},
                {"role": "benefits", "title": "لماذا تختارنا؟" if is_ar else "Why Choose Us?", "subtitle": "جودة عالية • تنفيذ سريع • سعر مناسب" if is_ar else "High quality • Fast • Fair price", "duration": 3.5, "camera": "pan_left"},
                {"role": "cta", "title": "اطلب الآن" if is_ar else "Order Now", "subtitle": handle, "duration": 3.0, "camera": "zoom_out"},
            ],
        }

    # kids-stories
    slug = _slugify(clean_topic, "story")
    return {
        "id": slug,
        "title": short_title,
        "title_tts": short_title,
        "age_group": "3-6",
        "mode": "story",
        "moral": f"نتعلّم قيمة جميلة من حكاية {short_title}" if is_ar else f"A warm lesson from {short_title}",
        "music": "playful",
        "format": "vertical",
        "cast_bible_ids": ["arnoub", "falfoul"],
        "scenes": [
            {
                "id": "sc1",
                "act": "hook",
                "bg": "forest",
                "time": "day",
                "weather": "leaves",
                "speaker": "narrator",
                "text": f"في صباحٍ جميلٍ بالغابة، بدأت مغامرة {clean_topic}." if is_ar else f"On a sunny forest morning, the adventure of {clean_topic} began.",
                "tts_text": f"فِي صَبَاحٍ جَمِيلٍ بِالْغَابَةِ، بَدَأَتْ مُغَامَرَةُ {clean_topic}." if is_ar else f"On a sunny forest morning, the adventure of {clean_topic} began.",
                "min_dur": 3.5,
                "transition": "iris",
                "cast": [{"id": "arnoub", "x": 0.38, "y": 0.72, "emotion": "happy", "action": "wave"}],
            },
            {
                "id": "sc2",
                "act": "problem",
                "bg": "garden",
                "time": "day",
                "weather": "clear",
                "speaker": "arnoub",
                "text": "توقّف أرنوب محتاراً وقال: كيف نحلّ هذا الموقف معاً؟" if is_ar else "Arnoub paused and asked: how can we solve this together?",
                "tts_text": "تَوَقَّفَ أَرْنُوبُ مُحْتَاراً وَقَالَ: كَيْفَ نَحُلُّ هَذَا الْمَوْقِفَ مَعاً؟" if is_ar else "Arnoub paused and asked: how can we solve this together?",
                "min_dur": 3.5,
                "transition": "book_page",
                "cast": [
                    {"id": "arnoub", "x": 0.34, "y": 0.72, "emotion": "thinking", "action": "talk"},
                    {"id": "falfoul", "x": 0.68, "y": 0.72, "emotion": "happy", "action": "idle"},
                ],
            },
            {
                "id": "sc3",
                "act": "lesson",
                "bg": "garden",
                "time": "sunset",
                "weather": "fireflies",
                "speaker": "falfoul",
                "text": "ابتسم فلفول وقال: بالتعاون والصبر نصنع أجمل الحلول!" if is_ar else "Falfoul smiled and said: teamwork and patience make everything brighter!",
                "tts_text": "ابْتَسَمَ فَلْفُولُ وَقَالَ: بِالتَّعَاوُنِ وَالصَّبْرِ نَصْنَعُ أَجْمَلَ الْحُلُولِ!" if is_ar else "Falfoul smiled and said: teamwork and patience make everything brighter!",
                "min_dur": 3.8,
                "transition": "stars",
                "cast": [
                    {"id": "arnoub", "x": 0.40, "y": 0.72, "emotion": "happy", "action": "jump"},
                    {"id": "falfoul", "x": 0.62, "y": 0.72, "emotion": "happy", "action": "talk"},
                ],
            },
            {
                "id": "sc4",
                "act": "resolution",
                "bg": "house",
                "time": "night",
                "weather": "stars",
                "speaker": "narrator",
                "text": "وعاد الصديقان سعيدَين، وتعلّم الجميع درساً جميلاً لا يُنسى." if is_ar else "The two friends went home smiling with a lesson to remember.",
                "tts_text": "وَعَادَ الصَّدِيقَانِ سَعِيدَيْنِ، وَتَعَلَّمَ الْجَمِيعُ دَرْساً جَمِيلاً لَا يُنْسَى." if is_ar else "The two friends went home smiling with a lesson to remember.",
                "min_dur": 3.6,
                "transition": "wipe_soft",
                "cast": [
                    {"id": "arnoub", "x": 0.44, "y": 0.74, "emotion": "happy", "action": "hug"},
                    {"id": "falfoul", "x": 0.56, "y": 0.74, "emotion": "happy", "action": "hug"},
                ],
            },
        ],
    }


def _extract_json_block(text: str) -> Dict[str, Any]:
    s = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, flags=re.S)
    if m:
        s = m.group(1)
    else:
        i0, i1 = s.find("{"), s.rfind("}")
        if i0 != -1 and i1 > i0:
            s = s[i0:i1 + 1]
    obj = json.loads(s)
    if not isinstance(obj, dict):
        raise ValueError("LLM output must be a JSON object")
    return obj


def _generate_with_llm(skill: str, topic: str, provider: str, model: Optional[str], voice: str) -> Dict[str, Any]:
    schema_text = skill_schema_path(skill).read_text(encoding="utf-8")[:5000]
    system_prompt = (
        "You are an expert Arabic short-form video scriptwriter and JSON director for Arabic Reels Studio. "
        f"Return ONLY valid JSON matching this schema for skill '{skill}'. "
        "Write crisp, natural spoken Arabic with helpful diacritics (tashkeel) on ambiguous words, "
        f"set voice='{voice}', and include engaging visual choreography. No markdown commentary.\n\nSchema:\n{schema_text}"
    )
    user_prompt = f"Create a complete, ready-to-render {skill} JSON spec for this idea: {topic}"

    if provider == "openrouter":
        api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not set; use --provider offline or set the key.")
        req_body = json.dumps({
            "model": model or os.environ.get("OPENROUTER_MODEL", "google/gemini-2.5-flash"),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.4,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=req_body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        content = payload["choices"][0]["message"]["content"]
        return _extract_json_block(content)

    if provider == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set; use --provider offline or set the key.")
        mdl = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={api_key}"
        req_body = json.dumps({
            "contents": [{"parts": [{"text": system_prompt + "\n\n" + user_prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
        }).encode("utf-8")
        req = urllib.request.Request(url, data=req_body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=45) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        content = payload["candidates"][0]["content"]["parts"][0]["text"]
        return _extract_json_block(content)

    raise ValueError(f"Unsupported LLM provider: {provider}")


def _collect_spoken_lines(doc: Dict[str, Any]) -> List[str]:
    lines: List[str] = []
    for key in ("beats", "lines", "scenes"):
        items = doc.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            txt = item.get("tts") or item.get("tts_text") or item.get("say") or item.get("text")
            if isinstance(txt, str) and txt.strip():
                lines.append(txt.strip())
    return lines


def generate_spec(
    skill: str,
    topic: str,
    *,
    provider: str = "offline",
    model: Optional[str] = None,
    voice: str = "free",
    theme: Optional[str] = None,
    handle: str = "@yourbrand",
    out_spec: Optional[Path] = None,
) -> Dict[str, Any]:
    if skill not in SUPPORTED_SKILLS:
        raise ValueError(f"Unsupported skill {skill!r}. Choose from: {', '.join(SUPPORTED_SKILLS)}")

    chosen_provider = provider
    if provider == "auto":
        if os.environ.get("OPENROUTER_API_KEY"):
            chosen_provider = "openrouter"
        elif os.environ.get("GEMINI_API_KEY"):
            chosen_provider = "gemini"
        else:
            chosen_provider = "offline"

    if chosen_provider == "offline":
        spec_doc = _build_offline_spec(skill, topic, voice=voice, theme=theme, handle=handle)
    else:
        spec_doc = _generate_with_llm(skill, topic, chosen_provider, model, voice)
        if theme and skill in ("mony", "mapdocs", "ad-studio"):
            spec_doc["theme"] = theme

    target_path = Path(out_spec) if out_spec else (ROOT / "out" / "generated" / f"{_slugify(topic, skill)}.json")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    validate_skill_document(skill, spec_doc, document_path=str(target_path))
    write_json_atomic(str(target_path), spec_doc)

    spoken = _collect_spoken_lines(spec_doc)
    warnings: List[str] = []
    for ln in spoken:
        aud = audit_arabic_tts_text(ln)
        warnings.extend(aud.get("warnings") or [])

    return {
        "skill": skill,
        "topic": topic,
        "provider": chosen_provider,
        "spec_path": str(target_path.resolve()),
        "rel_spec_path": target_path.resolve().relative_to(ROOT.resolve()).as_posix() if target_path.resolve().is_relative_to(ROOT.resolve()) else str(target_path),
        "schema_valid": True,
        "spoken_lines": len(spoken),
        "tts_warnings": warnings[:10],
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skill", required=True, choices=SUPPORTED_SKILLS)
    ap.add_argument("--topic", required=True, help="One-sentence Arabic or English video idea")
    ap.add_argument("--provider", choices=("offline", "auto", "openrouter", "gemini"), default="offline")
    ap.add_argument("--model", help="Optional LLM model override")
    ap.add_argument("--voice", choices=("none", "free", "elevenlabs", "openrouter", "files"), default="free")
    ap.add_argument("--theme", help="Optional theme override (mony/mapdocs/ad-studio)")
    ap.add_argument("--handle", default="@yourbrand")
    ap.add_argument("--out-spec", help="Output JSON spec file path")
    ap.add_argument("--render", action="store_true", help="Render the generated spec immediately with --publish-pack")
    ap.add_argument("--render-voice", help="Override voice provider during --render (e.g. none for quick silent preview)")
    ap.add_argument("--engine", choices=("pillow", "motion"), default="pillow")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--broadcast-audio", action="store_true")
    ap.add_argument("--hwaccel", action="store_true")
    ap.add_argument("--out-video", help="Optional explicit MP4 path when --render is used")
    ap.add_argument("--json", action="store_true", help="Print structured JSON result")
    args = ap.parse_args(argv)

    result = generate_spec(
        args.skill,
        args.topic,
        provider=args.provider,
        model=args.model,
        voice=args.voice,
        theme=args.theme,
        handle=args.handle,
        out_spec=Path(args.out_spec) if args.out_spec else None,
    )

    if args.render:
        from scripts.batch_render import build_command

        cmd = build_command({
            "skill": args.skill,
            "spec": result["spec_path"],
            "engine": args.engine,
            "voice": args.render_voice or args.voice,
            "fast": args.fast,
            "broadcast_audio": args.broadcast_audio,
            "publish_pack": True,
            "hwaccel": args.hwaccel,
            "out": args.out_video,
            "pack": not bool(args.out_video),
        })
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=args.json, text=True, encoding="utf-8", errors="replace")
        result["rendered_ok"] = proc.returncode == 0
        if proc.returncode != 0:
            result["render_error"] = (proc.stderr or proc.stdout or "")[-500:]
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(f"Render failed (exit {proc.returncode})", file=sys.stderr)
            return proc.returncode

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Generated valid {args.skill} spec -> {result['spec_path']} (provider={result['provider']}, lines={result['spoken_lines']})")
        if result["tts_warnings"]:
            print(f"TTS notes ({len(result['tts_warnings'])}): {result['tts_warnings'][0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
