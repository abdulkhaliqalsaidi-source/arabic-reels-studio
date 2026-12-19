---
name: kids-stories
description: Creates original Arabic animated children's stories and educational videos (3-6 and 7-10 age groups) using Remotion + parametric SVG characters with locked Character Identity System (Character Bible), multi-layer parallax environments, progressive v1-v3 Arabic lip-sync, original procedural music & SFX, full 16:9 YouTube + adaptive 9:16 Shorts export, Thumbnails, Asset License Manifest, and automated YouTube Kids QC.
---

# استوديو قصص وفيديوهات الأطفال (`kids-stories`)

مهارة متكاملة لتأليف وإنتاج قصص وفيديوهات الأطفال العربية بموشن جرافيكس ناعم عبر **Remotion + React + SVG** مع نظام هوية ثابتة للشخصيات، وتصدير مزدوج مخصّص لكل مقاس (**1920×1080 أفقي ليوتيوب** + **1080×1920 عمودي للشورتس بإعادة توزيع حقيقية للعناصر دون قص** + **صورة مصغّرة 1280×720**).

## البنية الأساسية
- `config/` — إعدادات المقاسات، ملفات الأعمار (`3-6` و`7-10`)، وقواعد الجودة والأمان للطفل.
- `characters/character-bible/` — **Character Identity System**: وثيقة موحّدة لكل شخصية (`arnoub`, `boma`, `salma`, `karim`, `mishmish`, `jaddo`) تربط الألوان والملابس والنسب والصوت والمشاعر والحركات، وتسمح بتطور الشارات والدروس بين الحلقات دون أي تشوّه في الهوية البصرية.
- `environments/` — 8 عوالم Parallax متعددة الطبقات (`forest`, `house`, `bedroom`, `school`, `garden`, `beach`, `space`, `market`) مع إضاءة (`day`, `sunset`, `night`) وطقس (`clear`, `leaves`, `fireflies`, `rain`, `snow`, `stars`).
- `storytelling/` — محرّك تأليف متكامل من 6 مراحل (`idea-generator`, `script-writer`, `story-validator`, `series-manager`) لإدارة السلاسل (`مغامرات أرنوب`، `يوميات سلمى`، `مغامرات الأصدقاء`، `حكايات البومة الحكيمة`).
- `engine/audio/` — موسيقى برمجية أصلية (`lullaby`, `playful`, `adventure`, `magic`) + مؤثرات كرتونية + مدقق تشكيل وإلزام فحص باقة ElevenLabs قبل النشر التجاري + متتبع الشفاه التدريجي (`v1` مستوى الصوت + `v2` مجموعات الأصوات العربية + `v3` تزامن الكلمات والإيماءات).
- `youtube/` & `licenses/` — مخرجات النشر الكاملة (العنوان، الوصف، الكلمات المفتاحية، التحذير الإلزامي لخيار `Made for Kids` والإفصاح، سجل التراخيص `Asset License Manifest` متضمناً شروط Remotion والخطوط والأصوات).

## مسار العمل القياسي
1. **اختبار المراحل الست وتوليد تقارير القبول:**
   ```bash
   python tests/run_all_stages.py
   ```
2. **معاينة الصوت الكاملة أولاً (بوابة الموافقة الإلزامية قبل أي فيديو MP4 ناطق):**
   ```bash
   python engine/renderer/render.py examples/arnoub-learns-sharing/story-ar.json --voice elevenlabs --audio-only
   ```
3. **فحص اللقطات الثابتة والصورة المصغّرة للمقاسين 16:9 و 9:16:**
   ```bash
   python engine/renderer/render.py examples/arnoub-learns-sharing/story-ar.json --format both --still 2.0
   ```
4. **التصدير الكامل (الأفقي + الشورتس المعاد توزيعه + المصغّرة + حزمة يوتيوب وسجل التراخيص):**
   ```bash
   python engine/renderer/render.py examples/arnoub-learns-sharing/story-ar.json --format both --voice elevenlabs --commercial
   ```
