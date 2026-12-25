"""Arabic-first 10-part 2D Animated Ad production pack planner.

Produces Arabic strategy/scripts/hooks/edit plans, native allskill_core VisualBible,
SRT/VTT subtitle cues, and consistent English AI image/video generation prompts
(repeating the style line, character identity sentence, and product lock verbatim,
while keeping Arabic text/prices/logos reserved for local post-compositing).
Never fabricates prices, statistics, reviews, ingredients, or medical claims.
"""

from __future__ import annotations

import os
import re
import sys
from typing import Any, Dict, List, Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from allskill_core.errors import ValidationError  # noqa: E402
from allskill_core.subtitles import SubtitleCue  # noqa: E402
from allskill_core.timeline import CameraMove, TransitionKind  # noqa: E402
from allskill_core.visual_bible import CharacterReference, ProductReference, VisualBible  # noqa: E402

STYLE_SYSTEMS: Dict[str, Dict[str, Any]] = {
    "flat_vector": {
        "name_ar": "فيكتور مسطّح (Flat Vector)",
        "style_line": (
            "2D flat vector animation style, clean uniform outlines, bold flat colours, "
            "minimal soft shading, simple geometric shapes, readable silhouettes, plain uncluttered backgrounds, "
            "no gradients on skin, no texture, no photorealism, no 3D render"
        ),
        "palette": {
            "bg": "#101828",
            "surface": "#1B263B",
            "accent": "#F4C430",
            "accent2": "#27E0C4",
            "text": "#F8FAFC",
            "muted": "#9FB0C8",
        },
        "best_for_ar": "التطبيقات، الأجهزة، الخدمات، والإعلانات الكوميدية السريعة.",
    },
    "painted_storybook": {
        "name_ar": "قصصي مرسوم باليد (Painted Storybook)",
        "style_line": (
            "2D hand-painted storybook illustration, soft gouache texture, visible paper grain, "
            "gentle brush edges, warm natural light, muted harmonious palette, expressive faces, "
            "no vector fill, no hard outlines, no photorealism, no 3D render"
        ),
        "palette": {
            "bg": "#2B211A",
            "surface": "#3E2F24",
            "accent": "#E8A849",
            "accent2": "#78A889",
            "text": "#FBF4E8",
            "muted": "#CEBFA8",
        },
        "best_for_ar": "المنتجات العائلية، الطعام، القهوة، التعليم، والقصص العاطفية.",
    },
}

FRAMEWORKS: Dict[str, Dict[str, str]] = {
    "bad_day_good_day": {
        "name_ar": "يوم سيئ → يوم مريح (Bad Day → Good Day)",
        "reason_ar": "يُظهر المعاناة اليومية بصريًا في أول إطار ثم يقدّم المنتج كنقطة تحول واضحة.",
    },
    "visible_problem": {
        "name_ar": "المشكلة المرئية (The Visible Problem)",
        "reason_ar": "يحوّل المشكلة غير المرئية (كالضغط أو التشتت) إلى عنصر مرئي ينمو ثم يهزمه المنتج.",
    },
    "fourth_wall": {
        "name_ar": "كسر الجدار الرابع (Fourth Wall)",
        "reason_ar": "الشخصية تنظر مباشرة للكاميرا وتشارك المشاهد المشكلة ثم الحل بأسلوب قريب وعفوي.",
    },
    "two_worlds": {
        "name_ar": "عالمان متقابلان (Two Worlds)",
        "reason_ar": "شاشة مقارنة بصرية قبل المنتج وبعده تُبرز الفرق فورًا دون إطالة.",
    },
    "little_helper": {
        "name_ar": "المساعد اللطيف (The Little Helper)",
        "reason_ar": "يقدّم المنتج كرفيق ودود يساعد الشخصية في كل خطوة.",
    },
    "countdown_day": {
        "name_ar": "3 لحظات في يوم واحد (Countdown Day)",
        "reason_ar": "يوضح سهولة الروتين اليومي في ثلاث محطات متسلسلة.",
    },
    "tiny_story": {
        "name_ar": "قصة قصيرة مؤثرة (Tiny Story)",
        "reason_ar": "يربط العلامة التجارية بمشاعر حقيقية ومشهد ختامي دافئ.",
    },
    "how_it_works": {
        "name_ar": "كيف يعمل (How It Works)",
        "reason_ar": "يقترب بصريًا من آلية عمل المنتج ويبسّط الفائدة في ثوانٍ.",
    },
}

BEAT_TIMINGS: Dict[int, List[Dict[str, Any]]] = {
    15: [
        {"role": "hook", "label_ar": "الهوك", "start": 0.0, "end": 2.0,
         "camera_en": "fast snap zoom onto the face", "timeline_camera_move": CameraMove.WHIP_PAN.value,
         "timeline_transition_in": TransitionKind.WHIP.value, "sfx_ar": "whoosh سريع + pop"},
        {"role": "problem", "label_ar": "المشكلة", "start": 2.0, "end": 6.0,
         "camera_en": "slightly tilted camera angle, short camera shake on impact",
         "timeline_camera_move": CameraMove.PAN_LEFT.value, "timeline_transition_in": TransitionKind.CROSS_DISSOLVE.value,
         "sfx_ar": "تأثير توتر خفيف أو تنبيه"},
        {"role": "product", "label_ar": "المنتج والتحول", "start": 6.0, "end": 11.0,
         "camera_en": "the background blurs as the focus moves to the product, slow orbit",
         "timeline_camera_move": CameraMove.RACK_FOCUS.value, "timeline_transition_in": TransitionKind.FOCUS.value,
         "sfx_ar": "chime دافئ عند ظهور المنتج"},
        {"role": "cta", "label_ar": "الدعوة لاتخاذ إجراء", "start": 11.0, "end": 15.0,
         "camera_en": "freeze frame with a slight zoom",
         "timeline_camera_move": CameraMove.PUSH_IN.value, "timeline_transition_in": TransitionKind.LIGHT_SWEEP.value,
         "sfx_ar": "pop خفيف + نغمة ختامية"},
    ],
    30: [
        {"role": "hook", "label_ar": "الهوك", "start": 0.0, "end": 3.0,
         "camera_en": "fast snap zoom onto the face", "timeline_camera_move": CameraMove.WHIP_PAN.value,
         "timeline_transition_in": TransitionKind.WHIP.value, "sfx_ar": "whoosh سريع"},
        {"role": "problem", "label_ar": "المشكلة والتوتر", "start": 3.0, "end": 10.0,
         "camera_en": "gentle pan right following the frustration, slightly tilted angle",
         "timeline_camera_move": CameraMove.PAN_RIGHT.value, "timeline_transition_in": TransitionKind.MOTION_BLUR.value,
         "sfx_ar": "أصوات محيطة خفيفة + نقرة توتر"},
        {"role": "product", "label_ar": "ظهور المنتج والآلية", "start": 10.0, "end": 20.0,
         "camera_en": "slow tilt down to the product, subtle parallax drift",
         "timeline_camera_move": CameraMove.ORBIT.value, "timeline_transition_in": TransitionKind.SEAMLESS_ZOOM.value,
         "sfx_ar": "whoosh ناعم + chime"},
        {"role": "transformation", "label_ar": "التحول والنتيجة", "start": 20.0, "end": 26.0,
         "camera_en": "slow push-in revealing the relief, colour shift from muted to warm",
         "timeline_camera_move": CameraMove.PARALLAX.value, "timeline_transition_in": TransitionKind.MASK_REVEAL.value,
         "sfx_ar": "نغمة إيجابية خفيفة"},
        {"role": "cta", "label_ar": "العرض والـCTA", "start": 26.0, "end": 30.0,
         "camera_en": "locked-off hold with gentle push-in",
         "timeline_camera_move": CameraMove.PUSH_IN.value, "timeline_transition_in": TransitionKind.LIGHT_SWEEP.value,
         "sfx_ar": "pop عند ظهور زر الدعوة"},
    ],
    45: [
        {"role": "hook", "label_ar": "الهوك", "start": 0.0, "end": 3.0,
         "camera_en": "fast snap zoom onto the face", "timeline_camera_move": CameraMove.WHIP_PAN.value,
         "timeline_transition_in": TransitionKind.WHIP.value, "sfx_ar": "whoosh سريع"},
        {"role": "problem", "label_ar": "تفاقم المشكلة", "start": 3.0, "end": 14.0,
         "camera_en": "high angle looking down, slow pull-out revealing the mess",
         "timeline_camera_move": CameraMove.PULL_OUT.value, "timeline_transition_in": TransitionKind.CROSS_DISSOLVE.value,
         "sfx_ar": "أجواء خفيفة + تأثير توقف"},
        {"role": "product", "label_ar": "تقديم المنتج والآلية", "start": 14.0, "end": 28.0,
         "camera_en": "rack focus to the product, slow orbit around details",
         "timeline_camera_move": CameraMove.RACK_FOCUS.value, "timeline_transition_in": TransitionKind.FOCUS.value,
         "sfx_ar": "chime + حركة سلسة"},
        {"role": "transformation", "label_ar": "التحول والدليل الواقعي", "start": 28.0, "end": 40.0,
         "camera_en": "tracking shot following the easier routine",
         "timeline_camera_move": CameraMove.TRACKING.value, "timeline_transition_in": TransitionKind.PARALLAX.value,
         "sfx_ar": "sparkle/chime خفيف"},
        {"role": "cta", "label_ar": "العرض والختام", "start": 40.0, "end": 45.0,
         "camera_en": "freeze frame with gentle push-in",
         "timeline_camera_move": CameraMove.PUSH_IN.value, "timeline_transition_in": TransitionKind.LIGHT_SWEEP.value,
         "sfx_ar": "pop ختامي"},
    ],
    60: [
        {"role": "hook", "label_ar": "الهوك", "start": 0.0, "end": 3.0,
         "camera_en": "fast snap zoom onto the face", "timeline_camera_move": CameraMove.WHIP_PAN.value,
         "timeline_transition_in": TransitionKind.WHIP.value, "sfx_ar": "whoosh سريع"},
        {"role": "problem", "label_ar": "القصة والمشكلة", "start": 3.0, "end": 18.0,
         "camera_en": "high angle to dutch tilt, showing repeated struggle",
         "timeline_camera_move": CameraMove.PAN_LEFT.value, "timeline_transition_in": TransitionKind.CROSS_DISSOLVE.value,
         "sfx_ar": "مؤثرات يومية خفيفة"},
        {"role": "product", "label_ar": "المنتج وكيف يعمل", "start": 18.0, "end": 36.0,
         "camera_en": "slow tilt down to the product, smooth parallax explanation",
         "timeline_camera_move": CameraMove.ORBIT.value, "timeline_transition_in": TransitionKind.SEAMLESS_ZOOM.value,
         "sfx_ar": "chime + tick إيقاعي"},
        {"role": "transformation", "label_ar": "التحول الكامل", "start": 36.0, "end": 53.0,
         "camera_en": "low angle confident hero shot, rising gently",
         "timeline_camera_move": CameraMove.TILT_UP.value, "timeline_transition_in": TransitionKind.MASK_REVEAL.value,
         "sfx_ar": "نغمة ارتياح ناعمة"},
        {"role": "cta", "label_ar": "الدعوة لاتخاذ إجراء", "start": 53.0, "end": 60.0,
         "camera_en": "locked-off hero frame with subtle push-in",
         "timeline_camera_move": CameraMove.PUSH_IN.value, "timeline_transition_in": TransitionKind.LIGHT_SWEEP.value,
         "sfx_ar": "pop + إغلاق موسيقي"},
    ],
}

NEGATIVE_PROMPT = (
    "photorealistic, 3D render, CGI, realistic skin texture, extra fingers, deformed hands, "
    "distorted face, inconsistent outfit, changing hair colour, baked-in Arabic text, garbled text, "
    "prices, phone numbers, watermark, logo, blurry, low quality, glitch"
)


def _strip_empty(val: Optional[str]) -> str:
    return (val or "").strip()


_FEM_HINT_RE = re.compile(
    r"\b(woman|female|girl|lady|mother|mom|sister|wife|bride|daughter|actress|hijab|she|her)\b",
    re.IGNORECASE,
)
_MALE_HINT_RE = re.compile(
    r"\b(man|male|boy|gentleman|father|dad|brother|husband|groom|son|actor|beard|he|his)\b",
    re.IGNORECASE,
)


def _resolve_character_gender(character: Dict[str, Any]) -> str:
    raw = str(character.get("gender") or "").strip().lower()
    if raw in ("female", "f", "woman", "girl", "أنثى", "انثى", "مؤنث"):
        return "female"
    if raw in ("male", "m", "man", "boy", "ذكر", "مذكر"):
        return "male"
    identity = str(character.get("identity") or "")
    if _FEM_HINT_RE.search(identity) and not _MALE_HINT_RE.search(identity):
        return "female"
    return "male"


def build_production_pack(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Generate the full 10-part Arabic-first production pack + English AI prompts."""
    if not isinstance(spec, dict):
        raise ValidationError("2D animated ad spec must be a JSON object")
    product = spec.get("product") or {}
    character = spec.get("character") or {}
    prod_name = _strip_empty(product.get("name"))
    char_name = _strip_empty(character.get("name"))
    if not prod_name or not char_name:
        raise ValidationError("Both product.name and character.name are required")

    duration = int(spec.get("duration", 30))
    if duration not in BEAT_TIMINGS:
        raise ValidationError("duration must be one of 15, 30, 45, or 60 seconds")
    style_key = str(spec.get("style", "flat_vector")).lower()
    if style_key not in STYLE_SYSTEMS:
        raise ValidationError("style must be 'flat_vector' or 'painted_storybook'")
    framework_key = str(spec.get("framework", "bad_day_good_day")).lower()
    if framework_key not in FRAMEWORKS:
        raise ValidationError("Unsupported framework: %s" % framework_key)

    aspect = str(spec.get("aspect", "9:16"))
    style_info = STYLE_SYSTEMS[style_key]
    style_line = style_info["style_line"]
    palette = dict(style_info["palette"])
    if isinstance(spec.get("palette"), dict):
        for k, v in spec["palette"].items():
            if isinstance(v, str) and v.strip():
                palette[str(k)] = v.strip()

    char_identity = _strip_empty(character.get("identity")) or (
        f"{char_name}, relatable adult cartoon character, warm rounded face, dark hair, "
        f"simple clean everyday outfit in navy and cream (assumed)"
    )
    char_struggle = _strip_empty(character.get("struggle")) or f"daily frustration solved by {prod_name} (assumed)"
    prod_visual = _strip_empty(product.get("visual_description")) or (
        f"{prod_name} illustrated cleanly in the same 2D world, hand-sized container with distinctive accent color (assumed)"
    )
    prod_label = _strip_empty(product.get("label_text")) or prod_name
    prod_lock = (
        f"the {prod_name} exactly as in the product sheet, same shape, colour and clean blank label area "
        f"(reserve exact Arabic label/price/logo for deterministic local post-compositing)"
    )

    brand_name = _strip_empty(spec.get("brand_name")) or prod_name
    audience = _strip_empty(spec.get("audience")) or "الجمهور العام المهتم بحل عملي يومي"
    desired_outcome = _strip_empty(spec.get("desired_outcome")) or "راحة وسرعة وجودة أوضح في الروتين اليومي"
    mechanism = _strip_empty(product.get("mechanism")) or _strip_empty(product.get("description")) or "تجربة أبسط وأسرع مباشرةً من أول استخدام"
    pain_points = [str(p).strip() for p in (spec.get("pain_points") or []) if str(p).strip()]
    proof = _strip_empty(product.get("proof")) or "none"
    offer = _strip_empty(product.get("offer"))
    price = _strip_empty(product.get("price"))
    old_price = _strip_empty(product.get("old_price"))
    cta = _strip_empty(spec.get("cta")) or "اطلب الآن"
    contact = _strip_empty(spec.get("contact"))
    tone = _strip_empty(spec.get("tone")) or "دافئ وعملي وقريب من المشاهد"
    music_mode = str(spec.get("music") or "calm")
    restrictions = [str(r).strip() for r in (spec.get("restrictions") or []) if str(r).strip()]

    # Only include price/offer lines when actually provided by user (never fabricate).
    real_offer_line = " • ".join(x for x in (
        offer,
        price,
        (f"بدلاً من {old_price}" if old_price else ""),
    ) if x)

    char_gender = _resolve_character_gender(character)
    is_fem = char_gender == "female"
    dem = "هذه" if is_fem else "هذا"
    lives = "تعيش" if is_fem else "يعيش"
    effort = "ومجهودها" if is_fem else "ومجهوده"
    selling_angle = f"ساعد {audience} على تجاوز «{char_struggle}» والوصول إلى {desired_outcome} عبر {prod_name} ({mechanism})."
    hooks = [
        f"{dem} {char_name}… وكل يوم {lives} نفس المعاناة مع {pain_points[0] if pain_points else char_struggle}.",
        f"تخيّل تبدأ يومك بدون {pain_points[0] if pain_points else char_struggle}!",
        f"لحظة… كم مرة حاولت تحل هذه المشكلة بنفسك قبل ما تجرّب {prod_name}؟",
        f"لماذا يصبح يوم {char_name} أسهل بمجرد دخول {prod_name}؟",
        f"قبل {prod_name} وبعده… الفرق واضح من أول مشهد!",
    ]
    chosen_hook = hooks[0]

    custom_scenes = spec.get("scenes") if isinstance(spec.get("scenes"), list) and spec.get("scenes") else None
    templates = BEAT_TIMINGS[duration]
    scenes_out: List[Dict[str, Any]] = []

    if custom_scenes:
        cursor = 0.0
        for idx, sc in enumerate(custom_scenes):
            base_tpl = templates[min(idx, len(templates) - 1)]
            sc_dur = float(sc.get("duration") or (duration / len(custom_scenes)))
            start = round(cursor, 3)
            end = round(cursor + sc_dur, 3)
            cursor = end
            role = str(sc.get("role") or base_tpl["role"])
            vo_line = _strip_empty(sc.get("say")) or _strip_empty(sc.get("title"))
            on_screen = _strip_empty(sc.get("on_screen")) or _strip_empty(sc.get("title"))
            action_en = _strip_empty(sc.get("action")) or f"{char_name} acts out the {role} moment clearly"
            setting_en = _strip_empty(sc.get("setting")) or "simple uncluttered room, warm daylight, minimal props"
            cam_en = _strip_empty(sc.get("camera")) or base_tpl["camera_en"]
            scenes_out.append(_make_scene_record(
                idx, role, str(sc.get("title") or base_tpl["label_ar"]),
                start, end, vo_line, on_screen, action_en, setting_en, cam_en,
                base_tpl["timeline_camera_move"], base_tpl["timeline_transition_in"],
                base_tpl["sfx_ar"], style_line, char_name, char_identity,
                prod_name, prod_lock, aspect, role in ("product", "transformation", "offer", "cta"),
                sc.get("image"),
            ))
    else:
        default_copy = {
            "hook": (
                chosen_hook,
                f"{char_name}… كل يوم نفس القصة!",
                f"{char_name} caught right in the middle of {char_struggle}, exaggerated relatable expression",
                "bright everyday room or workspace, minimal props, clean negative space at top",
            ),
            "problem": (
                (pain_points[0] if pain_points else f"كل محاولة تقليدية تستهلك وقت {char_name} {effort}."),
                "متى تنتهي هذه المشكلة؟",
                f"{char_name} looking visibly frustrated while dealing with {char_struggle}, clear body language",
                "same room as Scene 1, slightly cooler muted mood, simple uncluttered background",
            ),
            "product": (
                f"الحل البسيط: {prod_name}. {mechanism}.",
                prod_name,
                f"{char_name} discovers and uses {prod_name}, expression shifting from tired to pleasantly surprised",
                "same setting warmed by soft golden key light, clear negative space at top for Arabic headline",
            ),
            "transformation": (
                f"النتيجة: {desired_outcome}." + (f" ({proof})" if proof != "none" else ""),
                desired_outcome,
                f"{char_name} relaxed and smiling confidently after using {prod_name}, clean silhouette",
                "warm inviting version of the same room, harmonious palette, open sky or clean wall",
            ),
            "cta": (
                " • ".join(x for x in (real_offer_line, cta, contact) if x),
                cta + (f" — {price}" if price else ""),
                f"{char_name} gestures warmly toward the product and empty upper text area, clear end pose",
                "clean branded backdrop matching the ad palette, generous space for Arabic CTA and logo",
            ),
        }
        for idx, tpl in enumerate(templates):
            vo_line, on_screen, action_en, setting_en = default_copy[tpl["role"]]
            scenes_out.append(_make_scene_record(
                idx, tpl["role"], tpl["label_ar"],
                tpl["start"], tpl["end"], vo_line, on_screen, action_en, setting_en,
                tpl["camera_en"], tpl["timeline_camera_move"], tpl["timeline_transition_in"],
                tpl["sfx_ar"], style_line, char_name, char_identity,
                prod_name, prod_lock, aspect, tpl["role"] in ("product", "transformation", "cta"),
                None,
            ))

    ref_prompts = {
        "character_sheet_prompt_en": (
            f"{style_line}\n"
            f"Character reference sheet of {char_name}: {char_identity}.\n"
            "Seven panels on a plain light background, arranged in two rows: "
            "front view, three-quarter view, side profile, back view, happy close-up, "
            "frustrated close-up, surprised close-up. "
            "Same proportions, same line weight and same colours in every panel. 16:9 sheet. No text, no logos."
        ),
        "product_sheet_prompt_en": (
            f"{style_line}\n"
            f"Product reference sheet of {prod_name}: {prod_visual}. "
            f"Keep label zone clean for exact local Arabic overlay ({prod_label}).\n"
            "Views: front, three-quarter, back, in a hand for scale, close-up. "
            "Same illustrated world as the characters. Plain background. No watermarks, no garbled text."
        ),
        "environment_sheet_prompt_en": (
            f"{style_line}\n"
            f"Environment reference for {prod_name} ad: clean everyday setting matching the brand mood, "
            f"3-4 simple props, readable layout, no people, {aspect}, generous space at top for Arabic captions."
        ),
        "negative_prompt_en": NEGATIVE_PROMPT,
    }

    visual_bible = VisualBible(
        name=f"{brand_name}-2d-ad-bible",
        brand_name=brand_name,
        style=style_info["name_ar"] + " | " + style_line,
        tone=tone,
        palette=palette,
        fonts={"arabic": "fonts/Cairo-Black.ttf", "latin": "fonts/Inter-Black.otf"},
        logos=[str(spec["logo"])] if spec.get("logo") else [],
        characters={
            char_name: CharacterReference(
                id=char_name, name=char_name, description=char_identity,
                palette={"accent": palette.get("accent", "#F4C430")},
                locked_traits=[char_identity],
                voice_profile_id=str(character.get("voice_profile") or "ar_sa_hamed"),
            )
        },
        products={
            prod_name: ProductReference(
                id=prod_name, name=prod_name, description=prod_visual,
                exact_price=price or None, old_price=old_price or None,
                exact_copy=[x for x in (prod_label, cta, offer) if x],
                locked_features=[prod_visual],
                reference_images=[str(product["image"])] if product.get("image") else [],
            )
        },
        negative_constraints=[
            "no baked-in Arabic text",
            "no generated prices, numbers, or phone numbers",
            "no distorted logos or watermarks",
            *restrictions,
        ],
    )

    cues = [
        SubtitleCue(index=idx + 1, start=sc["start"], end=sc["end"], text=sc["voiceover"] or sc["on_screen_text"])
        for idx, sc in enumerate(scenes_out)
        if (sc["voiceover"] or sc["on_screen_text"]).strip()
    ]

    return {
        "schema_version": "1.0",
        "skill": "animated-ad-2d",
        "name": str(spec.get("name") or prod_name),
        "title": str(spec.get("title") or f"إعلان {prod_name}"),
        "lang": str(spec.get("lang") or "ar"),
        "duration_seconds": duration,
        "aspect": aspect,
        "style": style_key,
        "style_name_ar": style_info["name_ar"],
        "style_line_en": style_line,
        "framework": framework_key,
        "framework_name_ar": FRAMEWORKS[framework_key]["name_ar"],
        "part_1_core_angle_ar": selling_angle,
        "part_2_framework_ar": FRAMEWORKS[framework_key],
        "part_3_hook_options_ar": hooks,
        "part_4_chosen_hook_ar": {
            "hook": chosen_hook,
            "reason_ar": "يقدّم الشخصية المسماة والمشكلة اليومية المرئية مباشرةً في الإطار الأول.",
        },
        "part_5_script_ar": [
            {"scene": sc["index"] + 1, "start": sc["start"], "end": sc["end"],
             "voiceover": sc["voiceover"], "on_screen_text": sc["on_screen_text"]}
            for sc in scenes_out
        ],
        "scenes": scenes_out,
        "part_7_reference_prompts_en": ref_prompts,
        "part_9_sound_plan_ar": {
            "music": music_mode,
            "voice_guidance_ar": "تعليق صوتي عربي واضح وودود (دون ادعاء ترخيص تجاري لـ edge-tts المجاني؛ استخدم ElevenLabs مدفوع أو تسجيلاتك للنشر التجاري).",
            "per_scene": [
                {"scene": sc["index"] + 1, "start": sc["start"], "end": sc["end"], "sfx": sc["sfx_ar"]}
                for sc in scenes_out
            ],
        },
        "part_10_edit_plan_ar": {
            "assembly_ar": [
                "استورد المشاهد بالترتيب داخل Timeline المشترك أو CapCut بالمقاس " + aspect + ".",
                "أضف كل النصوص العربية، الأسعار، الشعار، وزر الـCTA كطبقات أصلية محلية (لا تعتمد على كتابة نموذج الفيديو).",
                "طبّق auto-ducking للموسيقى أثناء التعليق الصوتي واضبط loudness على -14 LUFS.",
                "صدّر نسخة رئيسية + تحقق عبر allskill qc وcontact-sheet.",
            ],
            "variations_ar": [
                {"name": "نسخة مباشرة (Direct-Response)", "change": "افتح بأقوى ألم خلال 1.5 ثانية مع إبراز العرض/الـCTA أبكر.",
                 "lever": "الانتباه والتحويل"},
                {"name": "نسخة عضوية (Organic/Native)", "change": "لهجة أقرب وكسر جدار رابع وكابشنات عربية بسيطة دون مؤثرات صاخبة.",
                 "lever": "الاحتفاظ والثقة"},
                {"name": "نسخة جريئة بصريًا (Visually Bold)", "change": "تحول لوني واضح من بارد إلى دافئ وانتقالات whip/mask سريعة.",
                 "lever": "توقيف التمرير"},
            ],
        },
        "visual_bible": visual_bible.to_dict(),
        "subtitles": [c.to_dict() for c in cues],
        "real_facts_only": {
            "proof": proof,
            "offer": offer or None,
            "price": price or None,
            "old_price": old_price or None,
            "cta": cta,
            "contact": contact or None,
        },
        "honesty_note_ar": "البرومبتات إرشادات توليد وليست ضمان جودة؛ لم تُستدعَ أي واجهة توليد مدفوعة تلقائيًا.",
    }


def _make_scene_record(
    index: int,
    role: str,
    label_ar: str,
    start: float,
    end: float,
    vo_line: str,
    on_screen: str,
    action_en: str,
    setting_en: str,
    camera_en: str,
    timeline_cam: str,
    timeline_trans: str,
    sfx_ar: str,
    style_line: str,
    char_name: str,
    char_identity: str,
    prod_name: str,
    prod_lock: str,
    aspect: str,
    include_product: bool,
    image_path: Optional[str],
) -> Dict[str, Any]:
    dur = round(max(0.1, end - start), 3)
    prod_line = f"Product: {prod_lock}.\n" if include_product else ""
    image_prompt_en = (
        f"{style_line}\n"
        f"Scene {index + 1} - {role}, {aspect}.\n"
        f"Characters: {char_name} - {char_identity}.\n"
        f"Action & expression: {action_en}.\n"
        f"Setting: {setting_en}.\n"
        "Composition: clear readable silhouette, generous negative space at top and bottom for Arabic overlays.\n"
        f"{prod_line}"
        "No text, no Arabic lettering, no prices, no logos, no watermark."
    )
    video_prompt_en = (
        f"{style_line} Keep the exact character design, line style, colours and product from the reference image; do not redraw faces.\n"
        f"Duration: {dur:g}s. Camera: {camera_en}.\n"
        f"0-{dur * 0.45:.1f}s: {action_en}.\n"
        f"{dur * 0.45:.1f}-{dur:.1f}s: settle into a clean readable end pose for the cut.\n"
        "Motion: smooth, readable timing; subtle secondary motion on hair and clothes.\n"
        "No baked-in text, logos, prices, or watermarks."
    )
    return {
        "index": index,
        "role": role,
        "label_ar": label_ar,
        "start": start,
        "end": end,
        "duration": dur,
        "voiceover": vo_line,
        "on_screen_text": on_screen,
        "camera_en": camera_en,
        "timeline_camera_move": timeline_cam,
        "timeline_transition_in": timeline_trans,
        "sfx_ar": sfx_ar,
        "image_prompt_en": image_prompt_en,
        "video_prompt_en": video_prompt_en,
        "image": image_path,
    }


def format_production_pack_md(pack: Dict[str, Any]) -> str:
    """Format the 10-part production pack as clean Arabic Markdown."""
    lines = [
        f"# حزمة إنتاج الإعلان الكرتوني — {pack['title']}",
        "",
        f"- **الأسلوب:** {pack['style_name_ar']}",
        f"- **المدة / المقاس:** {pack['duration_seconds']} ثانية / `{pack['aspect']}`",
        f"- **ملاحظة:** {pack['honesty_note_ar']}",
        "",
        "## 1. زاوية البيع الأساسية",
        pack["part_1_core_angle_ar"],
        "",
        "## 2. إطار القصة وسببه",
        f"**{pack['part_2_framework_ar']['name_ar']}** — {pack['part_2_framework_ar']['reason_ar']}",
        "",
        "## 3. خيارات الهوك (5 خيارات)",
    ]
    for i, hook in enumerate(pack["part_3_hook_options_ar"], start=1):
        lines.append(f"{i}. {hook}")
    lines += [
        "",
        "## 4. الهوك المختار",
        f"> {pack['part_4_chosen_hook_ar']['hook']}",
        f"السبب: {pack['part_4_chosen_hook_ar']['reason_ar']}",
        "",
        "## 5. السكريبت المؤقت بالثواني",
        "| المشهد | من–إلى (ث) | التعليق الصوتي | النص على الشاشة |",
        "|---|---|---|---|",
    ]
    for row in pack["part_5_script_ar"]:
        lines.append(f"| {row['scene']} | {row['start']}–{row['end']} | {row['voiceover']} | {row['on_screen_text']} |")

    lines += ["", "## 6. مخطط اللقطات (Shot List)"]
    for sc in pack["scenes"]:
        lines.append(
            f"- **مشهد {sc['index'] + 1} ({sc['label_ar']} · {sc['start']}–{sc['end']}s):** "
            f"كاميرا `{sc['timeline_camera_move']}` / انتقال `{sc['timeline_transition_in']}` — صوت: {sc['sfx_ar']}"
        )

    refs = pack["part_7_reference_prompts_en"]
    lines += [
        "",
        "## 7. Prompts المراجع (English)",
        "### Character Sheet",
        "```text", refs["character_sheet_prompt_en"], "```",
        "### Product Sheet",
        "```text", refs["product_sheet_prompt_en"], "```",
        "### Environment Sheet",
        "```text", refs["environment_sheet_prompt_en"], "```",
        "### Negative Prompt",
        "```text", refs["negative_prompt_en"], "```",
        "",
        "## 8. Prompts المشاهد (Image & Video — English)",
    ]
    for sc in pack["scenes"]:
        lines += [
            f"### المشهد {sc['index'] + 1}: {sc['label_ar']} ({sc['start']}–{sc['end']}s)",
            "**Image Prompt:**", "```text", sc["image_prompt_en"], "```",
            "**Video Prompt:**", "```text", sc["video_prompt_en"], "```",
        ]

    lines += [
        "",
        "## 9. خطة الصوت والمؤثرات والموسيقى",
        f"- **الموسيقى:** `{pack['part_9_sound_plan_ar']['music']}`",
        f"- **إرشاد التعليق:** {pack['part_9_sound_plan_ar']['voice_guidance_ar']}",
    ]
    for item in pack["part_9_sound_plan_ar"]["per_scene"]:
        lines.append(f"- مشهد {item['scene']} ({item['start']}–{item['end']}s): {item['sfx']}")

    lines += ["", "## 10. خطة المونتاج + 3 نسخ اختبارية"]
    for step in pack["part_10_edit_plan_ar"]["assembly_ar"]:
        lines.append(f"- {step}")
    lines.append("")
    for var in pack["part_10_edit_plan_ar"]["variations_ar"]:
        lines.append(f"- **{var['name']}:** {var['change']} *(العامل المستهدف: {var['lever']})*")
    lines.append("")
    return "\n".join(lines)
