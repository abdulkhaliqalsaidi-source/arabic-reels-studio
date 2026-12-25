---
name: 2d-animated-ad-creator
description: يحوّل موجز المنتج العربي إلى حزمة إنتاج إعلان كرتوني ثنائي الأبعاد من 10 أجزاء (سكريبت، هوكات، Visual Bible، ترجمات SRT/VTT، Prompts إنجليزية متسقة للصور والفيديو)، مع محرك رسم Storyboard/Animatic محلي ودمج كامل مع Timeline المشترك في allskill_core دون استدعاء أي API مدفوع تلقائيًا.
---

# استوديو الإعلانات الكرتونية ثنائية الأبعاد (`2d-animated-ad-creator-skill`)

مهارة مدمجة مع نواة `allskill_core` ومعتمدة على **اللغة العربية** في التخطيط والسكريبت والنصوص والترجمات والواجهة البصرية، مع إبقاء Prompts أدوات توليد الصور والفيديو باللغة **الإنجليزية** وتأجيل كل النصوص العربية والأسعار والشعارات للتركيب المحلي الدقيق (Post-Compositing).

## المكونات المدمجة
- `engine/planner.py`: يولّد حزمة الإنتاج الكاملة (10 أجزاء)، بأسلوبين (`flat_vector` و`painted_storybook`) و8 أطر قصصية (`bad_day_good_day`، `visible_problem`، `fourth_wall`، `two_worlds`، `little_helper`، `countdown_day`، `tiny_story`، `how_it_works`)، ومدد `15/30/45/60` ثانية دون تداخل زمني.
- `engine/render.py`: يرندر لوحات Storyboard/Animatic عربية بالكود (أو يدمج صور المنتج/المشاهد إن وفّرتها) ويبني مشروع Timeline قابلًا للتحرير (`animated_ad_2d_to_scene_project`) ويصدّر:
  - `production-pack.md` و`production-pack.json`
  - `visual-bible.json` (متوافق مع `allskill_core.visual_bible`)
  - `subtitles.srt` و`subtitles.vtt`
  - `project.json` و`video.mp4`
- مخطط التحقق: `schemas/animated-ad-2d.schema.json` عبر `allskill.py skill-check animated-ad-2d <file>`.
- **لا يستدعي أي API مدفوع تلقائيًا** ولا يخترع أسعارًا أو إحصائيات أو وعودًا طبية غير مذكورة في ملف الإدخال.

## أوامر التشغيل السريع
```powershell
python 2d-animated-ad-creator-skill/engine/render.py 2d-animated-ad-creator-skill/examples/yemeni-coffee-2d-ar.json --plan-only --pack
python 2d-animated-ad-creator-skill/engine/render.py 2d-animated-ad-creator-skill/examples/study-app-2d-ar.json --voice none --pack
python 2d-animated-ad-creator-skill/engine/render.py 2d-animated-ad-creator-skill/examples/yemeni-coffee-2d-ar.json --size 16:9 --fast --pack
python 2d-animated-ad-creator-skill/engine/render.py 2d-animated-ad-creator-skill/examples/yemeni-coffee-2d-ar.json --still 1.5 --out check.png
```
