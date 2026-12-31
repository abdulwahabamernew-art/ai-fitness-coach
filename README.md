<div align="center">

<img src="docs/images/hero_banner.jpg" alt="المدرّب الرياضي الذكي — AI Fitness Coach" width="100%" />

# المدرّب الرياضي الذكي — AI Fitness Coach

**نظام تحليل تمارين رياضية ثلاثي الأبعاد في الزمن الحقيقي، بواجهة عربية (`RTL`)، توجيه صوتي فوري، أدلة وضعيات واقعية وحركية، ونظام جولات ومؤقّت راحة.**

[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)](https://opencv.org/)
[![MediaPipe](https://img.shields.io/badge/MediaPipe_Pose-3D_World_Landmarks-10B981?style=for-the-badge)](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker)
[![Desktop](https://img.shields.io/badge/Windows-Edge_WebView2-0078D6?style=for-the-badge&logo=windows&logoColor=white)](desktop.py)
[![Tests](https://img.shields.io/badge/Unit_Tests-17%2F17_Passing-10B981?style=for-the-badge)](#الاختبارات)

[الميزات](#-الميزات-الرئيسية) •
[واجهة التطبيق](#-واجهة-تطبيق-سطح-المكتب) •
[التمارين المدعومة](#-التمارين-المدعومة-ودليل-الوضعيات) •
[نتائج الدقة](#-نتائج-التقييم-العلمي-2d-مقابل-3d) •
[التشغيل السريع](#-التشغيل-السريع) •
[الملخص والتقرير](#-ملفات-المشاركة-والتقارير) •
[خارطة الطريق](#-خارطة-الطريق-المستقبلية)

</div>

---

## نظرة عامة

**المدرّب الرياضي الذكي** يجمع بين الرؤية الحاسوبية وتجربة التدريب العملية في تطبيق محلي خفيف يحمي خصوصية المتدرب (بدون رفع فيديو إلى الإنترنت). يبدأ المشروع كـ **مشروع تخرج جامعي** مبني على أسس علمية وتجارب قياس دقة موثّقة، مع بنية جاهزة للتوسع إلى **منظومة متكاملة للصالات الرياضية الحقيقية**.

---

## ✨ الميزات الرئيسية

| الميزة | الوصف |
| :--- | :--- |
| **تتبّع ثلاثي الأبعاد (`3D`)** | حساب الزوايا من `pose_world_landmarks` لتقليل تأثير زاوية الكاميرا، مع رجوع تلقائي إلى `2D` وتنعيم `EMA` مقاوم للقفزات. |
| **عدّاد دقيق وحماية من الأخطاء** | تثبيت زمني (`hold_frames`) لمنع الاهتزاز، فحص عدم التماثل بين الجهتين (`asymmetry`)، مراقبة سرعة التكرار، وحارس إطار الكاميرا. |
| **توجيه صوتي فوري بالعربية** | نغمات (`Web Audio API`) لكل تكرار ونهاية جولة وعدّ تنازلي للراحة + نطق عربي (`Web Speech API`) للملاحظات المهمة مع `cooldown` و3 أوضاع (`صوت + نغمات` / `نغمات فقط` / `مكتوم`). |
| **نظام الجولات ومؤقّت الراحة** | تحديد الجولات والتكرارات لكل جولة ومدة الراحة، انتقال تلقائي، أزرار `+15 ث` وتخطي الراحة، وحفظ إجمالي الجلسة تلقائياً. |
| **دليل إرشادي ثلاثي الأنماط** | **صور فوتوغرافية واقعية** (`JPG`) + **عروض حركية متكررة خفيفة** (`WebP` بإجمالي `218 KB` فقط) + **مخططات زوايا** (`SVG`) مع زر تبديل وتكبير. |
| **تطبيق سطح مكتب أصلي** | تشغيل مباشر بدون تيرمنال عبر `run_desktop.cmd` بنافذة **Edge WebView2** تُغلق السيرفر والكاميرا تلقائياً عند الإغلاق. |
| **سجل جلسات محلي (`SQLite`)** | حفظ التمارين والجولات والتكرارات ومتوسط الجودة والسعرات التقديرية مع ترقية تلقائية آمنة لقواعد البيانات القديمة. |
| **تحليل الكاميرا أو الفيديو** | يعمل مباشرة مع كاميرا الويب أو عبر رفع ملف فيديو تمرين لتحليله. |

---

## 🖥️ واجهة تطبيق سطح المكتب

واجهة عربية (`RTL`) داكنة ومتجاوبة تعمل داخل نافذة **Edge WebView2** مستقلة (تضم شاشة البث الحي، شارات الحالة والتتبّع `3D`، اختيار التمرين، التوجيه الصوتي، إعداد الجولات ومؤقّت الراحة، دليل الوضعيات الثلاثي، وسجل الجلسات):

<div align="center">
  <img src="docs/images/app_ui_desktop.png" alt="واجهة تطبيق سطح المكتب — المدرّب الرياضي الذكي" width="95%" />
</div>

---

## 🏋️ التمارين المدعومة ودليل الوضعيات

| القرفصاء (`Squat`) | الضغط (`Push-up`) |
| :---: | :---: |
| <img src="static/guides/squat.jpg" alt="دليل تمرين القرفصاء" width="100%" /> | <img src="static/guides/pushup.jpg" alt="دليل تمرين الضغط" width="100%" /> |
| **زاوية الركبة** • فحص استقامة الظهر وتوازن الركبتين | **زاوية المرفق** • فحص استقامة الجسم وتوازن الذراعين |

| عضلة الباي (`Bicep Curl`) | اللانجز (`Lunges`) |
| :---: | :---: |
| <img src="static/guides/bicep_curl.jpg" alt="دليل تمرين عضلة الباي" width="100%" /> | <img src="static/guides/lunge.jpg" alt="دليل تمرين اللانجز" width="100%" /> |
| **زاوية المرفق** • فحص ثبات الكتف والجذع | **زاوية الركبة** • فحص توازن الجذع والخطوة |

### معاينة العروض الحركية الخفيفة (`Animated WebP` — إجمالي `218 KB`)

| Squat (`51 KB`) | Push-up (`53 KB`) | Bicep Curl (`56 KB`) | Lunges (`58 KB`) |
| :---: | :---: | :---: | :---: |
| <img src="static/guides/squat.webp" alt="حركة القرفصاء" width="100%" /> | <img src="static/guides/pushup.webp" alt="حركة الضغط" width="100%" /> | <img src="static/guides/bicep_curl.webp" alt="حركة الباي" width="100%" /> | <img src="static/guides/lunge.webp" alt="حركة اللانجز" width="100%" /> |

---

## 📊 نتائج التقييم العلمي (`2D` مقابل `3D`)

أُجريت مقارنة مُتحكَّم بها (`40` تجربة: `4` تمارين × `5` زوايا تصوير) لقياس أثر التتبّع ثلاثي الأبعاد مقارنةً بالإسقاط ثنائي الأبعاد:

| المؤشر | الوضع `2D` | الوضع `3D` | التحسّن |
| :--- | :---: | :---: | :---: |
| **متوسط خطأ الزاوية (`MAE`)** | `12.22°` | **`2.29°`** | خفض الخطأ بمقدار **`9.93°`** (~81%) |
| **خطأ الزاوية من المنظور الأمامي (`0°`)** | `36.79°` | **`2.24°`** | ثبات شبه كامل أمام زاوية الكاميرا |
| **خطأ الزاوية عند زاوية `25°`** | `12.55°` | **`2.34°`** | تحسّن كبير جداً |
| **متوسط زمن تحديث الإطار** | `0.0179 ms` | `0.0188 ms` | فارق سرعة شبه معدوم |

<div align="center">
  <img src="evaluation/results/chart_angle_mae_by_yaw.png" alt="مقارنة خطأ الزاوية بين 2D و 3D" width="88%" />
</div>

> راجع التقرير التفصيلي الكامل في [`evaluation/results/report.md`](evaluation/results/report.md) والبيانات الخام في `evaluation/results/metrics.csv`.

---

## 🚀 التشغيل السريع

### 1. تجهيز البيئة (Windows — يُفضَّل Python 3.11 أو 3.12)

```powershell
cd "M:\Workspace\ai-fitness-coach"
uv venv --python 3.12 .venv
.venv\Scripts\activate
uv pip install -r requirements.txt
```

### 2. التشغيل كتطبيق سطح مكتب (موصى به — بدون تيرمنال)

```powershell
uv pip install -r requirements-desktop.txt
.\run_desktop.cmd
```

### 3. التشغيل عبر المتصفح (يدوياً)

```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8010
```

ثم افتح المتصفح على: `http://127.0.0.1:8010`

### 4. تشغيل التقييم العلمي (`2D` مقابل `3D`)

```powershell
# التجربة القياسية وتوليد التقرير والرسوم البيانية
python evaluation/benchmark_2d_vs_3d.py

# اختبار فيديو تمرين حقيقي
python evaluation/benchmark_2d_vs_3d.py --video path\to\squat.mp4 --exercise squat --expected-reps 10
```

---

## 🧪 الاختبارات

```powershell
python -m unittest discover -s tests -v
```

*(تشمل **17 اختبار وحدة ناجحة** تغطي حساب الزوايا `2D/3D`، مقاومة القفزات، منع الاهتزاز، عدم التماثل، حارس الإطار، وحفظ/ترقية قاعدة البيانات).*

---

## 📁 هيكل المشروع

```text
ai-fitness-coach/
├── app.py                     # خادم FastAPI وبث الفيديو والـ API
├── desktop.py                 # تطبيق سطح المكتب (Edge WebView2) وإدارة دورة الحياة
├── run_desktop.cmd            # تشغيل مباشر لتطبيق سطح المكتب بدون تيرمنال
├── coach/
│   ├── angles.py              # حساب الزوايا 2D/3D والتنعيم (EMA) ومنع القفزات
│   ├── exercises.py           # منطق التمارين الأربعة وآلة الحالة ودليل الوضعيات
│   ├── pose_engine.py         # غلاف MediaPipe Pose (2D + 3D World Landmarks)
│   └── session_store.py       # حفظ الجلسات والجولات في SQLite + ترقية تلقائية
├── static/
│   ├── index.html             # الواجهة العربية RTL والتوجيه الصوتي والجولات
│   └── guides/                # صور واقعية JPG، عروض حركية WebP، ومخططات SVG
├── docs/
│   ├── images/                # صورة الغلاف الرئيسية للواجهة على GitHub
│   └── presentation/          # العرض التقديمي بالعربية (PPTX وPDF وHTML وأصول الصور)
├── evaluation/
│   ├── benchmark_2d_vs_3d.py  # أداة المقارنة العلمية (محاكاة + فيديو حقيقي)
│   └── results/               # تقرير report.md وmetrics.csv/json والرسوم البيانية
├── tests/
│   └── test_exercises.py      # اختبارات الوحدة (17 اختباراً)
├── PROJECT_SUMMARY_AR.md      # ملخص غير تقني بالعربية للمشاركة
└── PROJECT_SUMMARY_AR.pdf     # نسخة PDF مهيّأة للقراءة على الهاتف
```

---

## 📄 ملفات المشاركة والتقارير

* 🎤 **العرض التقديمي بالعربية (PDF — 14 شريحة):** [`docs/presentation/AI_Fitness_Coach_Presentation_AR.pdf`](docs/presentation/AI_Fitness_Coach_Presentation_AR.pdf)
* 📊 **العرض التقديمي القابل للتعديل (PowerPoint):** [`docs/presentation/AI_Fitness_Coach_Presentation_AR.pptx`](docs/presentation/AI_Fitness_Coach_Presentation_AR.pptx)
* 📱 **ملخص المشروع للعرض على الهاتف (PDF):** [`PROJECT_SUMMARY_AR.pdf`](PROJECT_SUMMARY_AR.pdf)
* 📝 **ملخص تعريفي مبسّط (غير تقني):** [`PROJECT_SUMMARY_AR.md`](PROJECT_SUMMARY_AR.md)
* 📈 **تقرير المقارنة العلمية (`2D vs 3D`):** [`evaluation/results/report.md`](evaluation/results/report.md)

---

## 🗺️ خارطة الطريق المستقبلية

| المرحلة | الهدف | أبرز المخرجات |
| :--- | :--- | :--- |
| **المرحلة الحالية (التخرج)** | تقوية القيمة الأكاديمية والتجربة الميدانية | حاسبة التغذية والماكروز، حسابات المتدربين والمدربين، `QR Check-in` تجريبي، وتجربة ميدانية على فيديوهات حقيقية |
| **التوسّع للصالة الرياضية** | منصة تجارية متكاملة | نظام دفع واشتراكات، تطبيق موبايل (`Flutter`) للمتدربين والمدربين، جداول وجبات تكيفية، محطات ذكية بالصالة (`Kiosk`)، وكشف الإجهاد وتوقّع انقطاع الأعضاء |

---

<div align="center">
  صُمّم وطُوّر ليجمع بين دقة الرؤية الحاسوبية وسهولة الاستخدام اليومي في التدريب الرياضي.
</div>
