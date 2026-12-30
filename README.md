# المدرّب الرياضي الذكي — AI Fitness Coach

تطبيق ويب محلي بواجهة عربية (`RTL`) مبني على **FastAPI** و **OpenCV** و **MediaPipe Pose** لتحليل التمارين الرياضية في الزمن الحقيقي، عدّ التكرارات، تقييم وضعية الجسم (Form)، وتقديم ملاحظات فورية.

## الميزات في النسخة الأولى

- **4 تمارين مدعومة بالكامل:**
  - القرفصاء (`Squat`)
  - الضغط (`Push-up`)
  - تمرين عضلة الباي (`Bicep Curl`)
  - اللانجز (`Lunges`)
- **حساب الزوايا ثلاثية الأبعاد (3D Vector Angle)** باستخدام `pose_world_landmarks` لتقليل تأثير زاوية الكاميرا، مع رجوع تلقائي إلى 2D وتنعيم EMA مقاوم للقفزات.
- **آلة حالة (State Machine) محسّنة** مع تثبيت زمني (`hold_frames`) لمنع التكرارات الجزئية والاهتزاز.
- **فحص الجهتين وعدم التماثل (Asymmetry)** وتتبع سرعة التكرار وحارس إطار الكاميرا.
- **دليل إرشادي مصوّر لكل تمرين (`static/guides/`):** صور فوتوغرافية واقعية لمتدربين (`JPG`)، عروض حركية متكررة خفيفة (`WebP` بحجم ~55 KB لكل تمرين)، ومخططات زوايا (`SVG`) مع زر تبديل ونقاط أداء عربية وإمكانية التكبير.
- **تقييم الأداء الفوري:** ملاحظات عربية موجّهة (مثل: انزل أكثر، استقم بظهرك، ثبت المرفق، توازن الركبتين، ممتاز!).
- **سجل الجلسات (SQLite):** حفظ الجلسات والتمارين وعدد التكرارات ومتوسط الجودة محليًا.
- **وضعان للتشغيل:** كاميرا مباشرة أو رفع/تحليل ملف فيديو.
- **واجهة عربية RTL أنيقة:** متجاوبة مع الجوال وسطح المكتب، مع بث MJPEG مباشر وإحصائيات حيّة.
- **تشغيل كتطبيق سطح مكتب (Windows):** عبر `run_desktop.cmd` بنافذة أصلية (**Edge WebView2**) تشغّل السيرفر تلقائياً وتوقفه فوراً عند إغلاق النافذة.

## المتطلبات والتشغيل على Windows

يفضّل استخدام **Python 3.11 أو 3.12** لضمان توافق `mediapipe`:

```powershell
cd "M:\Workspace\ai-fitness-coach"
uv venv --python 3.12 .venv
.venv\Scripts\activate
uv pip install -r requirements.txt
```

### تشغيل كتطبيق سطح مكتب (موصى به — بدون تيرمنال)

ثبّت متطلبات نافذة سطح المكتب مرة واحدة:

```powershell
uv pip install -r requirements-desktop.txt
```

بعد ذلك شغّل التطبيق بالنقر المزدوج على `run_desktop.cmd` (أو عبر التيرمنال):

```powershell
.\run_desktop.cmd
```

يفتح التطبيق في نافذة **Edge WebView2** مستقلة، وبمجرد إغلاق النافذة (`×`) يتوقف السيرفر والكاميرا تلقائياً.

### تشغيل عبر المتصفح (يدوياً)

```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8010
```

ثم افتح المتصفح على:
`http://127.0.0.1:8010`

## هيكل المشروع

```text
ai-fitness-coach/
├── app.py                  # خادم FastAPI وبث الفيديو والـ API
├── desktop.py              # تطبيق سطح المكتب (Edge WebView2) وإدارة دورة حياة السيرفر
├── run_desktop.cmd         # ملف تشغيل تطبيق سطح المكتب بدون تيرمنال
├── scripts/
│   └── run_desktop.ps1     # سكربت إطلاق desktop.py عبر pythonw.exe
├── coach/
│   ├── __init__.py
│   ├── angles.py           # حساب الزوايا 2D/3D والتنعيم (EMA) ومنع القفزات
│   ├── exercises.py        # منطق التمارين الأربعة وآلة الحالة ودليل الوضعيات
│   ├── pose_engine.py      # غلاف MediaPipe Pose (2D + 3D World Landmarks)
│   └── session_store.py    # حفظ الجلسات في SQLite
├── static/
│   ├── index.html          # الواجهة العربية RTL
│   └── guides/             # صور واقعية JPG وعروض حركية WebP ومخططات SVG لكل تمرين
├── models/
│   └── README.md           # تعليمات نموذج pose_landmarker_lite.task
├── tests/
│   └── test_exercises.py   # اختبارات وحدة للزوايا والعدادات
├── requirements.txt
└── requirements-desktop.txt
```

## الاختبارات

```powershell
python -m unittest discover -s tests -v
```
