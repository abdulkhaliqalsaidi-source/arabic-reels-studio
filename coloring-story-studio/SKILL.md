---
name: coloring-story-studio
description: Children's Coloring Storybook Studio — complete offline-first creative production pipeline for printable Arabic RTL and English LTR children's coloring storybooks with Character Bible consistency, Storyboard planning, pure black-and-white coloring line art, optional educational activities, vector-text print-ready PDF export, and resumable per-page project management.
---

# Children's Coloring Storybook Studio (`coloring-story-studio`)

استوديو متكامل لصناعة كتب القصص والتلوين للأطفال بدقة الطباعة، مدمج مع نواة `allskill_core` ومعرض `studio/` ويعمل وفق مبدأ **Offline-First** دون استدعاء أي مزود مدفوع إلا بتصريح صريح وميزانية محددة.

## القدرات الأساسية
- **محرك القصص (`engine/story_engine.py`):** 12 تصنيفاً قصصياً، 3 فئات عمرية (`3-5`, `6-8`, `9-12`)، بناء درامي من 8 مراحل، دعم العربية (RTL) والإنجليزية (LTR) والقصص المخصّصة.
- **كتاب الشخصيات (`engine/character_bible.py`):** تثبيت بصري صارم للشخصيات عبر كل الصفحات، وتوافق مباشر مع `allskill_core.visual_bible.VisualBible` وملف `kids-stories` للشخصيات.
- **محرك الستوري بورد (`engine/storyboard_engine.py`):** تخطيط صفحة بصفحة مع تنويع زوايا الكاميرا وأوامر تلوين إيجابية وسلبية صارمة وبوابة اعتماد قبل توليد الصور.
- **محرك التلوين والمزودين (`engine/coloring_lineart.py`, `engine/image_pipeline.py`):** رسم خطي أبيض وأسود نقي محلي (`local-lineart`) افتراضياً، مع تجريد للمزودين يدعم `runway` (عبر `allskill_core`) و`openai-image` والمزودين المخصصين دون التبديل الصامت لمزود مدفوع أبداً.
- **مدقق جودة التلوين (`engine/illustration_validator.py`):** فحص الأبعاد والخلفية البيضاء النقية وخلوّ الألوان والتظليل الرمادي والمناطق السوداء الكثيفة وتطابق سماكة الخط مع المرجع، مع مسار مراجعة يدوية صريح.
- **الأنشطة التعليمية الاختيارية (`engine/activities.py`):** 10 أنشطة قابلة للطباعة (أوجد الاختلافات، وصّل النقاط، أكمل الرسم، طابق الأشكال، عُدّ الكائنات، الأشياء المخفية، متاهة قابلة للحل، تلوين الحروف، تلوين الأرقام، ارسم نهايتك).
- **محرك التخطيط وتصدير PDF المتجه (`engine/layout_engine.py`, `engine/pdf_exporter.py`):** 5 مقاسات (A4 عمودي/أفقي، US Letter، مربع، مخصص)، 9 قوالب صفحات، تضمين خطوط TrueType العربية (SIL OFL) كنص متجه حاد غير محوّل لصورة (non-rasterized)، مع تصدير PDF + PNG 300-DPI + ZIP + JSON + نص القصة.

## أوامر التشغيل السريع
```powershell
python allskill.py skill-check coloring-story-studio coloring-story-studio/examples/arnoub-forest-adventure-ar.json
python allskill.py coloring-book build coloring-story-studio/examples/arnoub-forest-adventure-ar.json
python allskill.py coloring-book regenerate-page coloring-story-studio/out/arnoub-forest-adventure-ar --page 3
python allskill.py coloring-book export coloring-story-studio/out/arnoub-forest-adventure-ar
```
