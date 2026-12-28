# إشعارات الطرف الثالث والتراخيص (`THIRD_PARTY_NOTICES`)

> [!CAUTION]
> **تذكير إلزامي للبائع قبل طرح الباقة للبيع:**
> - يحتوي [mony/SKILL.md](mony/SKILL.md) على نسبة لمؤلف خارجي (`Made by Habibullah · warmupacc.com`). تحقّق من امتلاكك ترخيصاً صريحاً يسمح بإعادة البيع التجاري لهذه المهارة (أو استبدلها بتنفيذك الخاص 100%) قبل نشر الباقة في أي متجر.
> - تحقّق بالمثل من مصدر وحقوق إعادة بيع ملفات المهارات والأمثلة المجمّعة الأخرى قبل الطرح التجاري.

---

## 1. الخطوط المضمّنة (`assets/fonts/` ومجلدات المهارات)
- **`Cairo-Black.ttf`، `Tajawal-Black.ttf`، `Inter-Black.otf`، `Inter-Bold.otf`، `Inter-ExtraBoldItalic.otf`:** مرخّصة تحت **SIL Open Font License 1.1 (`OFL.txt`)** — تسمح بالاستخدام التجاري وإعادة التوزيع مع الاحتفاظ بملف الترخيص `OFL.txt`.
- **`DejaVuSansMono-Bold.ttf`:** مرخّص تحت رخصة **Bitstream Vera / DejaVu (`DejaVu-LICENSE.txt`)**.

## 2. البيانات الجغرافية وخرائط القمر الصناعي (`mapdocs/data/`)
- **`world.geojson`:** مأخوذة من **Natural Earth (50m)** — **Public Domain** (متاحة للاستخدام التجاري والتعديل).
- **`world_satellite.jpg` (`5400×2700`):** مأخوذة من **NASA Earth Observatory — Blue Marble Next Generation (July 2004, Topography & Bathymetry)** — **Public Domain** (ملكية عامة، غير محمية بحقوق نشر، تعمل بالكامل Offline بدون إنترنت أو مفاتيح API).
  - المصدر: `https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-topography-bathymetry/july/world.topo.bathy.200407.3x5400x2700.jpg`

## 3. حزم Python وFFmpeg
- `Pillow`, `numpy`, `arabic-reshaper`, `python-bidi`, `jsonschema`, `fastapi`, `uvicorn`, `pydantic`, `imageio-ffmpeg`: مكتبات مفتوحة المصدر (راجع رخصة كل حزمة عند التوزيع).
- **`FFmpeg`:** قد يخضع لتراخيص LGPL/GPL حسب طريقة البناء والتوزيع؛ يُنصَح بتثبيته عبر مدير الحزم أو `imageio-ffmpeg` في بيئة المشتري بدلاً من تضمين نسخة تنفيذية معدّلة داخل الحزمة.

## 4. تنبيه خاص حول مزودات الصوت (`TTS`)
- **`edge-tts` (الخيار المجاني `--voice free`):** غير معتمد للنشر التجاري ضمن هذا المشروع وموسوم داخلياً بـ `commercial_allowed=False`. يُستخدم للاختبار والمعاينة الشخصية فقط.
- **النشر التجاري الآمن:** استخدم تسجيلاتك البشرية (`--voice files`) أو اشتراكاً تجارياً مرخّصاً (مثل `ElevenLabs` المدفوع) أو الوضع الصامت مع الموسيقى البرمجية الأصلية (`--voice none`).

## 5. تنبيه خاص حول `Remotion` (`kids-stories`) و`Revideo` (`motion-engine/`)
- **`Revideo` (`@revideo/*@0.11.0` داخل `motion-engine/`):** مرخّص تحت رخصة **MIT** — مجاني بالكامل للاستخدام التجاري والشركات من أي حجم.
- **`Remotion` (المسار الاختياري القديم داخل `kids-stories/engine/remotion/`):** ليس مفتوح المصدر بالكامل؛ مجاني للأفراد والفرق الصغيرة حتى 3 أفراد فقط، بينما تتطلب الفرق الأكبر ترخيص **Remotion Company / Cloud** مدفوعاً. استخدام `--engine motion` يتجنّب هذا القيد تماماً.

## 6. الموسيقى والمؤثرات الصوتية البرمجية
- جميع الموسيقى الخلفية والمؤثرات المولّدة عبر `allskill_core/audio_engine.py` وملفات `sfx.py` مُنشأة رياضياً برمجياً بدون عينات صوتية محمية بحقوق نشر.

## 7. الصور والأصول المولّدة للعرض
- الصور الفنية داخل `2d-animated-ad-creator-skill/assets/` (`study-app-2d-ar` و`yemeni-coffee-2d-ar`) أُنشئت كأصول عرض خالية من النصوص لتوضيح إمكانيات النهج الهجين. تخضع شروط استخدام الصور المولّدة عبر الذكاء الاصطناعي لسياسات المنصة المولِّدة وقت الاستخدام.
