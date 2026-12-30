# ابدأ هنا — دليل التشغيل السريع للباقة الكاملة (`Arabic Reels Studio`)

مرحباً بك! هذه الحزمة تجمع **7 مهارات عربية متكاملة** لإنتاج المحتوى بالكود محلياً على جهازك دون اشتراك شهري إلزامي، مع نواة `allskill_core` وواجهة معرض أعمال عربية (`studio/`).

---

## 1. المتطلبات
- **Python 3.10 أو أحدث** (على ويندوز فعّل خيار `Add Python to PATH` أثناء التثبيت).
- **FFmpeg** (يُثبّت تلقائياً عبر `imageio-ffmpeg` داخل البيئة الافتراضية).
- **اختياري:** **Node.js 20+** لتفعيل محرك الموشن جرافيكس المشترك **`--engine motion`** (`motion-engine/` — **Revideo MIT** لجميع المهارات السبع، وبدون قيود ترخيص Remotion للشركات).

---

## 2.5 تفعيل محرك الموشن جرافيكس (اختياري)
```powershell
cd motion-engine
$env:PUPPETEER_SKIP_DOWNLOAD="true"
npm install --no-audit --no-fund
cd ..
```
*(يستخدم تلقائياً Google Chrome أو Microsoft Edge المثبّت على جهازك!)*

بعدها يمكنك تشغيل أي مهارة بخيار **`--engine motion`**، ومثال ذلك:
- `.\.venv\Scripts\python.exe mony/engine/render.py mony/examples/emergency-fund-ar.json --voice none --engine motion --publish-pack`
- `.\.venv\Scripts\python.exe mapdocs/engine/render.py mapdocs/examples/suez-vs-hormuz-2026-ar.json --theme satellite --voice none --engine motion --publish-pack`
- `.\.venv\Scripts\python.exe kids-stories/engine/renderer/render.py kids-stories/examples/arnoub-learns-sharing/story-shorts-ar.json --format vertical --voice none --allow-unvoiced-render --engine motion`
- لتسريع الإنتاج المتتالي بمحرك الموشن (خادم رندر دافئ): `cd motion-engine && npm run serve` ثم عيّن `MOTION_SERVER_URL=http://127.0.0.1:4177`.
- لتوليد سكربت وفيديو من فكرة بسطر واحد: `.\.venv\Scripts\python.exe scripts/idea_to_video.py --skill mony --topic "كيف تحمي راتبك من التضخم" --render --fast`
- لتصدير فيديو واحد بعدة مقاسات (`9:16 + 16:9 + 1:1`): `.\.venv\Scripts\python.exe scripts/multi_aspect_export.py --skill mony --spec mony/examples/emergency-fund-ar.json --aspects 9:16,16:9,1:1 --fast`

---

## 2.6 تحسين النطق العربي وإضافة أسماء علامتك
عدّل ملف **`pronunciation_ar.json`** في جذر المشروع (أو من داخل واجهة `studio/` عبر زر **قاموس النطق**) لإضافة أي أسماء براندات أو مدن أو مصطلحات خاصة بك بالتشكيل الصحيح.
- لفحص جاهزية بيئتك بالكامل في أي وقت: `.\.venv\Scripts\python.exe scripts/doctor.py`
- للتحقق من تطابق خطوط وخرائط الموشن: `.\.venv\Scripts\python.exe scripts/sync_motion_assets.py --check`
- خيار اختياري للتشكيل السياقي قبل توليد الصوت: `--auto-diacritize` (يتطلب `OPENROUTER_API_KEY` مع cache محلي على القرص).
- لمشتركي ElevenLabs: عيّن متغير البيئة `ELEVENLABS_MODEL=eleven_v3` لاستخدام أحدث نموذج عربي.

---

## 2. التثبيت السريع (خطوة واحدة)

### على Windows (PowerShell)
```powershell
.\install.ps1 -ConfigureBrand
```

### على macOS / Linux
```bash
bash install.sh --configure-brand
```

> سيقوم المثبّت بإنشاء بيئة `.venv` وتثبيت جميع المكتبات المطلوبة (`requirements-studio.txt`) وفحص `FFmpeg` وضبط هويتك التجارية عبر `setup_brand.py`.

---

## 3. ضبط هويتك التجارية في أي وقت
لتحديث اسم علامتك التجارية، حساب السوشيال، رقم التواصل، والخط العربي في **جميع المهارات السبع دفعة واحدة**:
```powershell
.\.venv\Scripts\python.exe setup_brand.py --name "اسم متجرك" --handle "@yourstore" --contact "05XXXXXXXX" --font cairo
```

---

## 4. أول تجربة لكل مهارة (تعمل محلياً بدون مفاتيح API)

| المهارة | أمر التجربة السريع |
|---|---|
| **`ad-studio`** (بوسترات إعلانية) | `.\.venv\Scripts\python.exe ad-studio/engine/render.py ad-studio/examples/dev-services-ad-ar.json --all-sizes --pack` |
| **`2d-animated-ad-creator-skill`** (إعلانات 2D) | `.\.venv\Scripts\python.exe 2d-animated-ad-creator-skill/engine/render.py 2d-animated-ad-creator-skill/examples/study-app-2d-ar.json --voice none --pack` |
| **`parking-tutorial-video-skill`** (تعليم الركن) | `.\.venv\Scripts\python.exe parking-tutorial-video-skill/engine/render.py parking-tutorial-video-skill/examples/reverse-bay-ar.json --voice none --pack` |
| **`mapdocs`** (وثائقيات الخرائط) | `.\.venv\Scripts\python.exe mapdocs/engine/render.py mapdocs/examples/ottoman-01-ertugrul-osman.json --voice none --pack` |
| **`mony`** (الوعي المالي) | `.\.venv\Scripts\python.exe mony/engine/render.py mony/examples/emergency-fund-ar.json --voice none --pack` |
| **`stickman`** (اسكتشات كوميدية) | `.\.venv\Scripts\python.exe stickman/engine/render.py stickman/examples/cafe-wifi-ar.json --voice none --pack` |
| **`kids-stories`** (قصص الأطفال) | ثبّت حزم Node داخل `kids-stories/engine/remotion` ثم اتبع `kids-stories/SKILL.md` |

> لتجربة سريعة قبل التصدير الكامل أضف `--still 2.0 --out check.png` أو `--fast` لتصيير مسوّدة خفيفة.

---

## 5. تشغيل استوديو العرض الموحّد (`studio/`)
```powershell
.\studio\start.ps1
```
ثم افتح المتصفح على: `http://127.0.0.1:8000` (تصفّح المشاريع حسب المهارة، انسخ نص النشر الجاهز، وحمّل الملفات).

---

## 6. الصوت والذكاء الاصطناعي (اختياري)
يمكنك إنتاج جميع المشاريع بدون أي مفتاح عبر `--voice none` أو تسجيلاتك الصوتية `--voice files`.
إن أردت مزودات خارجية مدفوعة، انسخ `.env.example` إلى `.env` وأضف المفاتيح التي تريدها فقط (`ELEVENLABS_API_KEY`, `OPENROUTER_API_KEY`, `RUNWAYML_API_SECRET`, `KLING_API_KEY`, أو `GOOGLE_CLOUD_PROJECT`).

> **تنبيه تجاري مهم:** أصوات `--voice free` (`edge-tts`) للاستخدام التجريبي الشخصي فقط وليست مرخّصة للنشر التجاري. للنشر التجاري استخدم تسجيلاتك الخاصة أو مزوّد صوت مدفوع مرخّص (مثل ElevenLabs). راجع `THIRD_PARTY_NOTICES.md`.

---

## 7. حل أشهر الأخطاء
- **Python غير موجود:** أعد تثبيت Python 3.10+ مع تفعيل `Add Python to PATH`.
- **تعذّر تشغيل `install.ps1` بسبب سياسة التنفيذ:** شغّل `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` ثم أعد التشغيل.
- **مشكلة شهادة SSL عند استخدام `edge-tts`:** حدّد `SSL_CERT_FILE` أو استخدم `--voice none` / `--voice files`.
- **لم تظهر المخرجات في الاستوديو:** تأكّد من وجود مجلدات `out/` وتحديث الصفحة `Ctrl+F5`.

لأي تفاصيل قانونية حول حقوق الاستخدام والتراخيص راجع `EULA_AR.md` و`THIRD_PARTY_NOTICES.md`.
