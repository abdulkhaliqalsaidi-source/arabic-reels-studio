---
name: parking-tutorial-video
description: يصنع فيديوهات تعليم ركن السيارة العربية (منظور علوي 1080×1920) بالكود مع نموذج فيزياء السيارة وكشف التصادم وعرض الخطأ الشائع ثم الطريقة الصحيحة، ومندمج مع نواة allskill_core وTimeline المشترك.
---

# استوديو دروس ركن السيارة (`parking-tutorial-video-skill`)

مهارة مدمجة مع نواة `allskill_core` ومعتمدة على **اللغة العربية** (مع توافق خلفي كامل مع الدروس الإنجليزية القديمة عبر `"lang": "en"`).

## القدرات الرئيسية
- تخطيط مسار حقيقي خالٍ من التصادم عبر نموذج الدراجة (`bicycle model`) في [park.py](engine/park.py): الركن للخلف (`reverse_bay`)، الركن للأمام (`forward_bay`)، والركن الموازي (`parallel`).
- عرض الخطأ الشائع أولًا (اصطدام + علامة X + Rewind)، ثم الخطوات الصحيحة مع خط التوجيه الأحمر، المقود الدوّار، ومؤشر الغيار العربي (`D · أمام` / `R · خلف` / `P · توقف`).
- نصوص عربية مضبوطة RTL بخطوط `Cairo-Black` و`Tajawal-Black` عبر `allskill_core.arabic` + شاشة ختام متناسقة مع `brand.json`.
- صوتيات عبر `edge-tts` (أصوات عربية)، `elevenlabs`، `openrouter`، تسجيلاتك (`files`)، أو `none`، مع منظّف نطق عربي مشترك (`clean_arabic_tts`) وموسيقى إجرائية (`calm` / `upbeat`).
- تكامل كامل مع `allskill_core`:
  - مخطط تحقق: `schemas/parking-lesson.schema.json` عبر `allskill.py skill-check parking-tutorial <file>`.
  - فحص مسبق: `allskill.py preflight <file> --skill parking-tutorial`.
  - تصدير Timeline قابل للتحرير على مستوى المراحل عبر `--scene-timeline` و`--export-project`.

## أوامر التشغيل السريع
```powershell
python parking-tutorial-video-skill/engine/render.py parking-tutorial-video-skill/examples/reverse-bay-ar.json --voice none --pack
python parking-tutorial-video-skill/engine/render.py parking-tutorial-video-skill/examples/parallel-park-ar.json --voice free --scene-timeline --pack --export-project out/parallel-project.json
python parking-tutorial-video-skill/engine/render.py parking-tutorial-video-skill/examples/forward-bay-ar.json --still 5.0 --out frame.png
python parking-tutorial-video-skill/engine/render.py parking-tutorial-video-skill/examples/reverse-bay-ar.json --audio-only --voice free
```

> تنبيه: قدّم دائمًا تذكيرًا بالالتزام بقواعد المرور المحلية وفحص المرايا في نص النشر.
