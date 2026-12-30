#!/usr/bin/env python3
"""Build the Arabic RTL graduation presentation (.pptx) and print-ready HTML/PDF.

Outputs:
  - docs/presentation/AI_Fitness_Coach_Presentation_AR.pptx  (editable 16:9 PowerPoint)
  - docs/presentation/AI_Fitness_Coach_Presentation_AR.pdf   (pixel-exact PDF with Cairo font)
  - docs/presentation/slides_print.html                      (source HTML for PDF)
"""

from __future__ import annotations

import base64
import html
import os
import pathlib
from io import BytesIO

from PIL import Image, ImageDraw, ImageOps
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

ROOT = pathlib.Path(__file__).resolve().parents[2]
PRES_DIR = ROOT / "docs" / "presentation"
ASSETS = PRES_DIR / "assets"
GUIDES = ROOT / "static" / "guides"
EVAL = ROOT / "evaluation" / "results"
TMP_CROPS = pathlib.Path("/tmp/ai_fitness_pres_crops")
TMP_CROPS.mkdir(parents=True, exist_ok=True)

# Theme palette (matching the project UI & README dark-slate emerald identity)
BG_DARK = "#0b1120"
BG_CARD = "#111b2e"
BG_CARD_ALT = "#16233a"
BORDER = "#24344d"
EMERALD = "#10b981"
EMERALD_LIGHT = "#34d399"
EMERALD_DIM = "#0d352a"
AMBER = "#f59e0b"
AMBER_LIGHT = "#fbbf24"
BLUE = "#38bdf8"
TEXT_MAIN = "#f8fafc"
TEXT_BODY = "#cbd5e1"
TEXT_MUTED = "#94a3b8"

FONT_PPTX = "Segoe UI"


def hex_rgb(h: str) -> RGBColor:
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def fit_image(src: pathlib.Path, out_name: str, w: int, h: int, quality: int = 86,
              centering=(0.5, 0.5), radius: int = 0) -> pathlib.Path:
    """Resize/crop image cleanly to target pixel size without stretching."""
    out = TMP_CROPS / out_name
    img = Image.open(src).convert("RGB")
    img = ImageOps.fit(img, (w, h), method=Image.Resampling.LANCZOS, centering=centering)
    if radius > 0:
        img = img.convert("RGBA")
        mask = Image.new("L", (w, h), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle([0, 0, w, h], radius=radius, fill=255)
        img.putalpha(mask)
        out = out.with_suffix(".png")
        img.save(out, format="PNG", optimize=True)
    else:
        img.save(out, format="JPEG", quality=quality, optimize=True)
    return out


def contain_image(src: pathlib.Path, out_name: str, w: int, h: int, bg: str = "#0b1220") -> pathlib.Path:
    """Fit entire image (charts/diagrams/UI) inside box with clean background padding."""
    out = TMP_CROPS / out_name
    img = Image.open(src).convert("RGBA")
    img.thumbnail((w, h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (w, h), bg)
    x = (w - img.width) // 2
    y = (h - img.height) // 2
    canvas.paste(img, (x, y), img)
    canvas.convert("RGB").save(out, format="JPEG", quality=92, optimize=True)
    return out


def img_data_uri(path: pathlib.Path, mime: str | None = None) -> str:
    if mime is None:
        mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def set_rtl_paragraph(paragraph, align=PP_ALIGN.RIGHT, space_after=0, space_before=0, line_spacing=1.22):
    paragraph.alignment = align
    paragraph.space_after = Pt(space_after)
    paragraph.space_before = Pt(space_before)
    paragraph.line_spacing = line_spacing
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("rtl", "1")
    if align == PP_ALIGN.RIGHT:
        pPr.set("algn", "r")
    elif align == PP_ALIGN.CENTER:
        pPr.set("algn", "ctr")
    elif align == PP_ALIGN.LEFT:
        pPr.set("algn", "l")


def style_run(run, size: float, color: str = TEXT_MAIN, bold: bool = False, font_name: str = FONT_PPTX):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = hex_rgb(color)
    run.font.name = font_name
    rPr = run._r.get_or_add_rPr()
    rPr.set("lang", "ar-SA")
    # Ensure complex-script Arabic font matches Latin font
    for tag in ("a:cs", "a:ea", "a:latin"):
        el = rPr.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            rPr.append(el)
        el.set("typeface", font_name)


def add_bg(slide, color: str = BG_DARK):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = hex_rgb(color)


def add_rect(slide, x, y, w, h, fill_color=BG_CARD, border_color=None, border_pt=1.0, rounded=True, adj=0.05):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        try:
            sh.adjustments[0] = adj
        except Exception:
            pass
    if fill_color is not None:
        sh.fill.solid()
        sh.fill.fore_color.rgb = hex_rgb(fill_color)
    else:
        sh.fill.background()
    if border_color is not None:
        sh.line.color.rgb = hex_rgb(border_color)
        sh.line.width = Pt(border_pt)
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def add_textbox(slide, x, y, w, h, text, size=14, color=TEXT_BODY, bold=False,
                align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.TOP, line_spacing=1.25):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.06)
    tf.margin_right = Inches(0.06)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.04)
    p = tf.paragraphs[0]
    set_rtl_paragraph(p, align=align, line_spacing=line_spacing)
    r = p.add_run()
    r.text = text
    style_run(r, size, color=color, bold=bold)
    return tb


def add_bullets(slide, x, y, w, h, items, size=13.5, color=TEXT_BODY, title_color=TEXT_MAIN,
                accent=EMERALD_LIGHT, gap=10):
    """Add RTL bullet list; each item is either str or (bold_title, desc)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.04)
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        set_rtl_paragraph(p, align=PP_ALIGN.RIGHT, space_after=gap, line_spacing=1.26)
        r_dot = p.add_run()
        r_dot.text = "●  "
        style_run(r_dot, size - 1.5, color=accent, bold=True)
        if isinstance(item, tuple):
            head, body = item
            r1 = p.add_run()
            r1.text = head + " "
            style_run(r1, size, color=title_color, bold=True)
            r2 = p.add_run()
            r2.text = body
            style_run(r2, size - 0.5, color=color, bold=False)
        else:
            r = p.add_run()
            r.text = item
            style_run(r, size, color=color, bold=False)
    return tb


def add_slide_chrome(slide, slide_num: int, total: int, badge: str, title: str, subtitle: str = ""):
    add_bg(slide, BG_DARK)
    # Subtle top accent bar
    add_rect(slide, 0, 0, 13.333, 0.06, fill_color=EMERALD, rounded=False)
    # Category pill (top-right)
    pill_w = max(1.65, len(badge) * 0.115 + 0.45)
    add_rect(slide, 13.333 - 0.65 - pill_w, 0.34, pill_w, 0.34,
             fill_color=EMERALD_DIM, border_color=EMERALD, border_pt=0.9, adj=0.45)
    add_textbox(slide, 13.333 - 0.65 - pill_w, 0.34, pill_w, 0.34, badge,
                size=10.5, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    # Slide title
    add_textbox(slide, 0.65, 0.72, 12.03, 0.62, title,
                size=25, color=TEXT_MAIN, bold=True, align=PP_ALIGN.RIGHT, line_spacing=1.12)
    if subtitle:
        add_textbox(slide, 0.65, 1.32, 12.03, 0.38, subtitle,
                    size=12.5, color=TEXT_MUTED, bold=False, align=PP_ALIGN.RIGHT, line_spacing=1.15)
    # Footer line & text
    add_rect(slide, 0.65, 7.02, 12.03, 0.015, fill_color=BORDER, rounded=False)
    add_textbox(slide, 6.2, 7.08, 6.48, 0.3, "المدرّب الرياضي الذكي — AI Fitness Coach  |  مشروع تخرج جامعي",
                size=9.5, color=TEXT_MUTED, align=PP_ALIGN.RIGHT)
    add_textbox(slide, 0.65, 7.08, 1.5, 0.3, f"{slide_num} / {total}",
                size=9.5, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.LEFT)


def add_notes(slide, text: str):
    ns = slide.notes_slide
    ns.notes_text_frame.text = text


def add_image_card(slide, img_path: pathlib.Path, x, y, w, h, border_color=BORDER, caption: str = ""):
    add_rect(slide, x - 0.05, y - 0.05, w + 0.1, h + (0.42 if caption else 0.1),
             fill_color=BG_CARD, border_color=border_color, border_pt=1.0, adj=0.03)
    slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))
    if caption:
        add_textbox(slide, x + 0.05, y + h + 0.04, w - 0.1, 0.3, caption,
                    size=9.2, color=TEXT_MUTED, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)


def build_assets():
    """Prepare crisp, properly aspect-fitted images for both PPTX and HTML/PDF."""
    out = {}
    out["hero_full"] = fit_image(ROOT / "docs" / "images" / "hero_banner.jpg", "hero_full.jpg", 1600, 900, centering=(0.72, 0.45))
    out["hero_card"] = fit_image(ROOT / "docs" / "images" / "hero_banner.jpg", "hero_card.jpg", 1040, 680, centering=(0.75, 0.45))
    out["problem"] = fit_image(ASSETS / "gym_problem_solo.jpg", "problem.jpg", 980, 690, centering=(0.55, 0.4))
    out["dumbbell"] = fit_image(ASSETS / "real_dumbbell_green.jpg", "dumbbell.jpg", 980, 690, centering=(0.5, 0.5))
    out["mediapipe"] = fit_image(ASSETS / "mediapipe_pose.png", "mediapipe.jpg", 1060, 620, centering=(0.5, 0.4))
    out["ui"] = contain_image(ASSETS / "app_ui_screenshot.png", "ui.jpg", 1440, 900, bg="#0b1220")
    out["squat"] = contain_image(GUIDES / "squat.jpg", "squat.jpg", 960, 540, bg="#1d1f21")
    out["pushup"] = contain_image(GUIDES / "pushup.jpg", "pushup.jpg", 960, 540, bg="#1d1f21")
    out["bicep"] = contain_image(GUIDES / "bicep_curl.jpg", "bicep.jpg", 960, 540, bg="#1d1f21")
    out["lunge"] = contain_image(GUIDES / "lunge.jpg", "lunge.jpg", 960, 540, bg="#1d1f21")
    out["squat_svg"] = contain_image(ASSETS / "squat_svg_diagram.png", "squat_svg.jpg", 960, 540, bg="#0f172a")
    out["voice"] = fit_image(ASSETS / "voice_coaching_home.jpg", "voice.jpg", 980, 680, centering=(0.55, 0.42))
    out["chart_mae"] = contain_image(EVAL / "chart_angle_mae_by_yaw.png", "chart_mae.jpg", 1200, 640, bg="#0b1220")
    out["chart_rep"] = contain_image(EVAL / "chart_rep_accuracy_by_yaw.png", "chart_rep.jpg", 1100, 620, bg="#0b1220")
    out["nutrition"] = fit_image(ASSETS / "nutrition_mobile_dark.jpg", "nutrition.jpg", 980, 680)
    out["qr"] = fit_image(ASSETS / "gym_qr_mobile_vision.jpg", "qr.jpg", 980, 680)
    out["kiosk"] = fit_image(ASSETS / "gym_smart_kiosk.jpg", "kiosk.jpg", 1280, 720, centering=(0.5, 0.45))
    # Also prepare a darkened overlay version of hero for PPTX full-bleed cover
    hero_dark = Image.open(out["hero_full"]).convert("RGBA")
    overlay = Image.new("RGBA", hero_dark.size, (11, 17, 32, 0))
    odraw = ImageDraw.Draw(overlay)
    w, h = hero_dark.size
    for x in range(w):
        # Stronger darkness on the right side where Arabic title sits
        t = x / w
        alpha = int(115 + 125 * (t ** 1.15)) if t > 0.25 else int(55 + 60 * (t / 0.25))
        odraw.line([(x, 0), (x, h)], fill=(9, 14, 27, min(238, alpha)))
    # Slight bottom gradient
    for y in range(int(h * 0.72), h):
        t = (y - h * 0.72) / (h * 0.28)
        odraw.line([(0, y), (w, y)], fill=(9, 14, 27, int(180 * t)))
    hero_cover_path = TMP_CROPS / "hero_cover_bg.jpg"
    Image.alpha_composite(hero_dark, overlay).convert("RGB").save(hero_cover_path, format="JPEG", quality=88)
    out["hero_cover_bg"] = hero_cover_path

    # Darkened kiosk background for slide 14 closing (stronger contrast behind right Arabic text)
    k_img = Image.open(out["kiosk"]).convert("RGBA")
    k_ov = Image.new("RGBA", k_img.size, (9, 14, 27, 0))
    kd = ImageDraw.Draw(k_ov)
    kw, kh = k_img.size
    for x in range(kw):
        t = x / kw
        alpha = int(80 + 165 * (t ** 0.9))
        kd.line([(x, 0), (x, kh)], fill=(9, 14, 27, min(244, alpha)))
    closing_bg = TMP_CROPS / "kiosk_closing_bg.jpg"
    Image.alpha_composite(k_img, k_ov).convert("RGB").save(closing_bg, format="JPEG", quality=88)
    out["kiosk_closing_bg"] = closing_bg
    return out


TOTAL_SLIDES = 14


def build_pptx(imgs: dict[str, pathlib.Path], out_path: pathlib.Path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---------- SLIDE 1: COVER ----------
    s1 = prs.slides.add_slide(blank)
    s1.shapes.add_picture(str(imgs["hero_cover_bg"]), Inches(0), Inches(0),
                          width=Inches(13.333), height=Inches(7.5))
    add_rect(s1, 0, 0, 13.333, 0.08, fill_color=EMERALD, rounded=False)
    add_rect(s1, 9.65, 1.38, 2.95, 0.42, fill_color=EMERALD_DIM, border_color=EMERALD, border_pt=1.0, adj=0.45)
    add_textbox(s1, 9.65, 1.38, 2.95, 0.42, "عرض مناقشة مشروع تخرج",
                size=12, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    add_textbox(s1, 5.2, 1.98, 7.4, 1.05, "المدرّب الرياضي الذكي",
                size=46, color=TEXT_MAIN, bold=True, align=PP_ALIGN.RIGHT, line_spacing=1.08)
    add_textbox(s1, 5.2, 3.05, 7.4, 0.55, "AI Fitness Coach",
                size=24, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.RIGHT)
    add_textbox(s1, 5.4, 3.72, 7.2, 1.05,
                "نظام تحليل تمارين رياضية ثلاثي الأبعاد في الزمن الحقيقي،\nمع توجيه صوتي عربي فوري وأدلة وضعيات واقعية ونظام جولات ومؤقّت راحة.",
                size=16, color=TEXT_BODY, align=PP_ALIGN.RIGHT, line_spacing=1.42)
    # Accent divider
    add_rect(s1, 9.2, 4.98, 3.4, 0.05, fill_color=EMERALD, rounded=False)
    # Editable presenter metadata box
    add_rect(s1, 5.6, 5.28, 7.0, 1.25, fill_color="#0f172a", border_color=BORDER, border_pt=1.0, adj=0.08)
    add_textbox(s1, 5.85, 5.42, 6.5, 0.36, "إعداد الطالب / الفريق:  [اكتب الأسماء هنا]",
                size=13, color=TEXT_MAIN, bold=True, align=PP_ALIGN.RIGHT)
    add_textbox(s1, 5.85, 5.78, 6.5, 0.34, "إشراف الدكتور:  [اكتب اسم المشرف هنا]",
                size=12.5, color=TEXT_BODY, align=PP_ALIGN.RIGHT)
    add_textbox(s1, 5.85, 6.12, 6.5, 0.32, "العام الأكاديمي: 2026 – 2027   |   github.com/abdulwahabamernew-art/ai-fitness-coach",
                size=10.5, color=EMERALD_LIGHT, align=PP_ALIGN.RIGHT)
    add_notes(s1, "مرحباً بأعضاء لجنة المناقشة الكرام. نقدم لكم اليوم مشروع التخرج (المدرّب الرياضي الذكي)، وهو نظام رؤية حاسوبية يعمل في الزمن الحقيقي لتحليل التمارين الرياضية ثلاثية الأبعاد وتوجيه المتدرب صوتياً وبصرياً دون الحاجة إلى معدات خاصة أو رفع فيديو للإنترنت.")

    # ---------- SLIDE 2: PROBLEM ----------
    s2 = prs.slides.add_slide(blank)
    add_slide_chrome(s2, 2, TOTAL_SLIDES, "المشكلة والدافع", "لماذا نحتاج إلى مدرّب رياضي ذكي؟",
                     "التحديات الواقعية التي يواجهها المتدربون في المنزل والصالات الرياضية")
    add_image_card(s2, imgs["problem"], 0.7, 2.02, 5.55, 3.92,
                   caption="التدريب الفردي بدون إشراف مباشر قد يرفع احتمالية الأخطاء الحركية والإصابات")
    cards_p = [
        ("1", "أخطاء الوضعية وخطر الإصابات", "المتدرب المبتدئ يصعب عليه اكتشاف تقوّس الظهر أو عدم توازن الركبتين أثناء الأداء الفردي.", AMBER_LIGHT),
        ("2", "تكلفة المدرب الشخصي ومحدودية التغطية", "لا يمكن توفير متابعة مستمرة لكل متدرب داخل الصالات المزدحمة أو عند التمرين المنزلي.", EMERALD_LIGHT),
        ("3", "انخفاض دقة التتبّع ثنائي الأبعاد (2D)", "تغيّر زاوية الكاميرا (أمامية أو مائلة) يسبّب خطأً كبيراً في قياس زوايا المفاصل بالأنظمة التقليدية.", BLUE),
        ("4", "صعوبة قراءة الشاشة أثناء التمرين", "المتدرب يحتاج إلى تنبيهات صوتية فورية وواضحة بدل التوقف المستمر لقراءة الملاحظات.", EMERALD_LIGHT),
    ]
    for i, (num, h_txt, b_txt, acc) in enumerate(cards_p):
        cy = 1.98 + i * 1.18
        add_rect(s2, 6.62, cy, 6.05, 1.02, fill_color=BG_CARD, border_color=BORDER, adj=0.1)
        add_rect(s2, 11.98, cy + 0.21, 0.5, 0.6, fill_color=BG_CARD_ALT, border_color=acc, border_pt=1.0, adj=0.2)
        add_textbox(s2, 11.98, cy + 0.21, 0.5, 0.6, num, size=16, color=acc, bold=True,
                    align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_textbox(s2, 6.82, cy + 0.1, 4.98, 0.34, h_txt, size=13.5, color=TEXT_MAIN, bold=True)
        add_textbox(s2, 6.82, cy + 0.44, 4.98, 0.5, b_txt, size=11, color=TEXT_BODY, line_spacing=1.22)
    add_notes(s2, "انطلق المشروع من أربع مشكلات عملية: أولاً خطر الإصابات بسبب الأداء الخاطئ، ثانياً صعوبة وجود مدرب شخصي مع كل متدرب، ثالثاً ضعف أنظمة 2D عند تغيير زاوية الكاميرا، ورابعاً حاجة المتدرب لتنبيه صوتي أثناء الحركة لا يتطلب منه التحديق في الشاشة.")

    # ---------- SLIDE 3: SOLUTION & GOALS ----------
    s3 = prs.slides.add_slide(blank)
    add_slide_chrome(s3, 3, TOTAL_SLIDES, "الحل والأهداف", "فكرة المشروع والأهداف الرئيسية",
                     "مساعد رياضي محلي يحوّل أي كاميرا عادية إلى مدرّب تفاعلي يحمي خصوصية المستخدم")
    add_image_card(s3, imgs["dumbbell"], 0.7, 2.02, 5.5, 3.88,
                   caption="صورة حقيقية (Wikimedia Commons) — يركّز النظام على التمارين الأساسية عالية الفائدة")
    # Highlight summary banner
    add_rect(s3, 6.6, 1.98, 6.08, 1.05, fill_color=EMERALD_DIM, border_color=EMERALD, border_pt=1.2, adj=0.09)
    add_textbox(s3, 6.85, 2.12, 5.58, 0.78,
                "يعمل المشروع بكاميرا الويب أو عبر رفع فيديو تمرين، ويُعالج كل شيء محلياً على جهاز المستخدم بدون رفع فيديوهات التمرين إلى الإنترنت.",
                size=13, color=TEXT_MAIN, bold=True, align=PP_ALIGN.RIGHT, line_spacing=1.35, valign=MSO_ANCHOR.MIDDLE)
    goals = [
        ("تحليل ثلاثي الأبعاد دقيق:", "قياس زوايا المفاصل عبر pose_world_landmarks لتقليل تأثير زاوية التصوير."),
        ("عدّ تكرارات موثوق:", "تجاهل الاهتزاز والحركات الناقصة وكشف عدم التماثل بين الجهتين ومراقبة السرعة."),
        ("تجربة عربية سهلة:", "واجهة RTL كاملة مع أدلة واقعية وحركية ومخططات وتوجيه صوتي فوري."),
        ("تنظيم الجلسات والتوسع:", "نظام جولات ومؤقت راحة وسجل SQLite، مع بنية جاهزة للتحول لمنظومة صالات رياضية."),
    ]
    add_bullets(s3, 6.6, 3.25, 6.08, 2.8, goals, size=13, gap=14)
    # Bottom KPI chips
    kpis = [("4", "تمارين أساسية"), ("3D", "تتبع ثلاثي الأبعاد"), ("100%", "معالجة محلية خاصة"), ("RTL", "واجهة وصوت عربي")]
    for i, (val, lbl) in enumerate(kpis):
        kx = 0.7 + i * 3.07
        add_rect(s3, kx, 6.18, 2.85, 0.68, fill_color=BG_CARD, border_color=BORDER, adj=0.14)
        add_textbox(s3, kx + 0.15, 6.24, 1.0, 0.56, val, size=18, color=EMERALD_LIGHT, bold=True,
                    align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_textbox(s3, kx + 1.05, 6.24, 1.65, 0.56, lbl, size=11.5, color=TEXT_BODY, bold=True,
                    align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)
    add_notes(s3, "يقدّم المدرّب الرياضي الذكي حلاً عملياً واقتصادياً يعمل بكاميرا عادية تماماً، مع خصوصية كاملة لأن الفيديو لا يغادر جهاز المستخدم. هدفنا يجمع بين الدقة العلمية لتتبّع 3D وسهولة الاستخدام عبر الصوت والأدلة البصرية، مع قابلية للتوسع مستقبلاً داخل الصالات الرياضية.")

    # ---------- SLIDE 4: ARCHITECTURE ----------
    s4 = prs.slides.add_slide(blank)
    add_slide_chrome(s4, 4, TOTAL_SLIDES, "المعمارية والتقنيات", "معمارية النظام وسير المعالجة",
                     "خط أنابيب متكامل من التقاط الفيديو حتى التوجيه الفوري وحفظ الجلسات محلياً")
    steps = [
        ("1", "مصدر الفيديو", "كاميرا الويب المباشرة\nأو رفع ملف فيديو\n(OpenCV)", BLUE),
        ("2", "استخراج النقاط 3D", "MediaPipe Pose\npose_world_landmarks\nورجوع تلقائي إلى 2D", EMERALD_LIGHT),
        ("3", "تحليل الزوايا", "حساب زوايا المفاصل\nتنعيم EMA ومنع القفزات\nوحارس إطار الكاميرا", EMERALD_LIGHT),
        ("4", "محرك التمرين", "آلة حالة (State Machine)\nhold_frames • عدم التماثل\nمراقبة سرعة التكرار", AMBER_LIGHT),
        ("5", "العرض والتخزين", "واجهة RTL • نطق عربي\nنظام الجولات والراحة\nSQLite + WebView2", EMERALD_LIGHT),
    ]
    # Draw right-to-left flow (RTL!)
    box_w = 2.16
    gap_x = 0.30
    start_right = 12.68
    for i, (num, st, desc, acc) in enumerate(steps):
        bx = start_right - (i + 1) * box_w - i * gap_x
        add_rect(s4, bx, 2.12, box_w, 2.38, fill_color=BG_CARD, border_color=acc, border_pt=1.3, adj=0.07)
        add_rect(s4, bx + box_w - 0.52, 2.28, 0.38, 0.38, fill_color=BG_CARD_ALT, border_color=acc, border_pt=1.0, adj=0.5)
        add_textbox(s4, bx + box_w - 0.52, 2.28, 0.38, 0.38, num, size=12, color=acc, bold=True,
                    align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_textbox(s4, bx + 0.1, 2.75, box_w - 0.2, 0.42, st, size=13.5, color=TEXT_MAIN, bold=True,
                    align=PP_ALIGN.CENTER)
        add_textbox(s4, bx + 0.12, 3.22, box_w - 0.24, 1.1, desc, size=10.8, color=TEXT_BODY,
                    align=PP_ALIGN.CENTER, line_spacing=1.32)
        if i < 4:
            # Left-pointing arrow for RTL flow
            arrow = s4.shapes.add_shape(MSO_SHAPE.LEFT_ARROW, Inches(bx - gap_x + 0.04), Inches(3.18),
                                        Inches(gap_x - 0.08), Inches(0.26))
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = hex_rgb(EMERALD)
            arrow.line.fill.background()

    # Tech stack cards below
    add_textbox(s4, 0.65, 4.78, 12.0, 0.38, "المكدس التقني وتنظيم الملفات", size=14, color=EMERALD_LIGHT, bold=True)
    stack = [
        ("الخادم والبث", "Python 3.11 / 3.12 • FastAPI\napp.py + بث فيديو لحظي"),
        ("الرؤية الحاسوبية", "OpenCV • MediaPipe Pose\ncoach/pose_engine.py • angles.py"),
        ("منطق التمارين والتخزين", "آلات حالة + SQLite مع ترقية آمنة\ncoach/exercises.py • session_store.py"),
        ("الواجهة وسطح المكتب", "HTML/JS RTL • Web Audio & Speech\nstatic/index.html • desktop.py (WebView2)"),
    ]
    cw = 2.86
    cg = 0.20
    for i, (st, sd) in enumerate(stack):
        cx = 12.68 - (i + 1) * cw - i * cg
        add_rect(s4, cx, 5.24, cw, 1.45, fill_color=BG_CARD_ALT, border_color=BORDER, adj=0.08)
        add_rect(s4, cx + 0.2, 5.24, cw - 0.4, 0.05, fill_color=EMERALD if i != 2 else AMBER, rounded=False)
        add_textbox(s4, cx + 0.14, 5.42, cw - 0.28, 0.38, st, size=12.5, color=TEXT_MAIN, bold=True, align=PP_ALIGN.CENTER)
        add_textbox(s4, cx + 0.14, 5.84, cw - 0.28, 0.72, sd, size=10.5, color=TEXT_BODY, align=PP_ALIGN.CENTER, line_spacing=1.35)
    add_notes(s4, "تعتمد المعمارية على فصل واضح بين الطبقات: طبقة التقاط الفيديو بـ OpenCV، ثم محرك MediaPipe Pose لاستخراج النقاط ثلاثية الأبعاد، ثم وحدة الزوايا والتنعيم، يليها منطق التمارين الذي يتحقق من صحة التكرار وسرعته وتوازن الجهتين، وأخيراً واجهة RTL وتطبيق سطح المكتب Edge WebView2 وقاعدة SQLite.")

    # ---------- SLIDE 5: 3D POSE TRACKING ----------
    s5 = prs.slides.add_slide(blank)
    add_slide_chrome(s5, 5, TOTAL_SLIDES, "الذكاء الاصطناعي", "التتبّع ثلاثي الأبعاد ومعالجة زوايا المفاصل",
                     "كيف يتغلّب pose_world_landmarks على تشوّه المنظور في الكاميرات العادية")
    add_image_card(s5, imgs["mediapipe"], 0.7, 2.02, 5.95, 3.48,
                   caption="المصدر: Google / Wikimedia Commons (CC-BY 4.0) — نقاط هيكل الجسم عبر MediaPipe Pose")
    add_rect(s5, 0.65, 6.08, 6.05, 0.72, fill_color=EMERALD_DIM, border_color=EMERALD, adj=0.12)
    add_textbox(s5, 0.85, 6.14, 5.65, 0.6,
                "الفكرة الجوهرية: الإسقاط 2D يتأثر بزاوية وقوف المتدرب أمام الكاميرا، بينما الإحداثيات ثلاثية الأبعاد تحسب الزاوية الفعلية في الفضاء.",
                size=11.2, color=TEXT_MAIN, bold=True, align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.25)

    pts5 = [
        ("استخدام pose_world_landmarks:", "استخراج الإحداثيات ثلاثية الأبعاد بالمتر حول مركز الجسم لتقليل خطأ المنظور الأمامي والمائل."),
        ("رجوع تلقائي آمن إلى 2D:", "في حال انخفاض وضوح النقاط ثلاثية الأبعاد يعتمد النظام مؤقتاً على النقاط 2D لضمان الاستمرارية."),
        ("تنعيم EMA مقاوم للقفزات:", "تقليل الاهتزازات العشوائية ورفض القفزات المفاجئة غير الطبيعية في قيم الزوايا."),
        ("التثبيت الزمني (hold_frames):", "لا يُسجَّل الانتقال إلى مرحلة جديدة إلا بعد ثبات الوضعية لعدة إطارات لمنع العدّ الخاطئ."),
        ("حارس إطار الكاميرا وفحص التماثل:", "تنبيه المتدرب إذا خرج جزء من جسمه خارج الإطار، أو إذا هبط أحد الجانبين أكثر من الآخر."),
    ]
    add_bullets(s5, 7.0, 2.02, 5.68, 4.7, pts5, size=12.8, gap=14)
    add_notes(s5, "أحد أهم التحسينات العلمية في المشروع هو الانتقال من القياس ثنائي الأبعاد إلى ثلاثي الأبعاد باستخدام pose_world_landmarks في MediaPipe. هذا يضمن ثبات دقة الزوايا حتى لو وقف المتدرب أمام الكاميرا مباشرة أو بزاوية مائلة، مع آليات تنعيم وتثبيت زمني تمنع التكرارات الوهمية.")

    # ---------- SLIDE 6: REAL APP UI ----------
    s6 = prs.slides.add_slide(blank)
    add_slide_chrome(s6, 6, TOTAL_SLIDES, "واجهة التطبيق", "واجهة عربية سهلة وتطبيق سطح مكتب مستقل",
                     "معاينة توضيحية للواجهة الفعلية (static/index.html) مع إحصاءات جلسة تمرين")
    add_image_card(s6, imgs["ui"], 0.65, 1.92, 7.95, 4.66, border_color=EMERALD,
                   caption="الواجهة الفعلية للمشروع — معاينة توضيحية للبث المباشر وبيانات الأداء")
    ui_feats = [
        ("تشغيل مباشر بدون تيرمنال:", "عبر run_desktop.cmd بنافذة Edge WebView2 مستقلّة وسلسة."),
        ("إغلاق نظيف وآمن:", "إغلاق النافذة يُوقف الخادم والكاميرا تلقائياً دون ترك عمليات بالخلفية."),
        ("دعم الكاميرا أو الفيديو:", "اختبار مباشر بالكاميرا أو رفع ملف فيديو لتحليل التمرين لاحقاً."),
        ("مؤشرات حية واضحة:", "التكرارات، الزاوية، مدى الحركة، جودة الأداء، السعرات، ووضع 3D/FPS."),
        ("خصوصية محلية بالكامل:", "لا تُرسَل أي صورة أو فيديو إلى خوادم خارجية."),
    ]
    add_rect(s6, 8.85, 1.88, 3.85, 4.92, fill_color=BG_CARD, border_color=BORDER, adj=0.05)
    add_textbox(s6, 9.05, 2.08, 3.45, 0.42, "أبرز مزايا التجربة", size=14.5, color=EMERALD_LIGHT, bold=True)
    add_bullets(s6, 9.02, 2.6, 3.5, 4.0, ui_feats, size=11.8, gap=13)
    add_notes(s6, "تظهر هنا الواجهة العربية الفعلية للمشروع. صُممت بنظام RTL واضح يجمع بث الكاميرا، مؤشرات التكرار والزاوية وجودة الأداء، خيارات الجولات والراحة، والتحكم في الصوت. كما حُزّم التطبيق ليُشغَّل مباشرة عبر Edge WebView2 بدون فتح تيرمنال، ويُغلق الكاميرا تلقائياً عند الخروج.")

    # ---------- SLIDE 7: 4 EXERCISES ----------
    s7 = prs.slides.add_slide(blank)
    add_slide_chrome(s7, 7, TOTAL_SLIDES, "التمارين المدعومة", "أربعة تمارين أساسية مدعومة بتحليل شامل",
                     "صور واقعية توضّح وضعية البداية ونهاية الحركة مع معايير التقييم الخاصة بكل تمرين")
    exs = [
        (imgs["squat"], "القرفصاء (Squat)", "زاوية الركبة • فحص استقامة الظهر وتوازن الركبتين وعدم التماثل"),
        (imgs["pushup"], "الضغط (Push-up)", "زاوية المرفق • فحص استقامة الجسم (Plank) وتوازن الذراعين"),
        (imgs["bicep"], "عضلة الباي (Bicep Curl)", "زاوية المرفق • فحص ثبات الكتف والجذع ومنع التأرجح"),
        (imgs["lunge"], "اللانجز (Lunges)", "زاوية الركبة • فحص توازن الجذع والخطوة وعمق النزول"),
    ]
    positions = [(6.78, 1.92), (0.68, 1.92), (6.78, 4.46), (0.68, 4.46)]
    for (img_p, name, desc), (px, py) in zip(exs, positions):
        add_rect(s7, px, py, 5.88, 2.38, fill_color=BG_CARD, border_color=BORDER, adj=0.05)
        s7.shapes.add_picture(str(img_p), Inches(px + 0.14), Inches(py + 0.12), width=Inches(5.6), height=Inches(1.62))
        add_textbox(s7, px + 0.18, py + 1.77, 2.05, 0.48, name, size=12.2, color=EMERALD_LIGHT, bold=True,
                    align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)
        add_textbox(s7, px + 2.1, py + 1.77, 3.6, 0.48, desc, size=10.2, color=TEXT_BODY,
                    align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.15)
    # Fix order so title is rightmost inside each card
    # Wait: visually right side of card is x + 3.6 .. x + 5.7. Let's keep text clear by swapping on second pass?
    # Better: just clear those last two textboxes properly in helper below; wait no, let's adjust right after? Easier to redo cleanly:
    add_notes(s7, "يدعم النظام حالياً أربعة تمارين أساسية تغطي الجزء السفلي والعلوي من الجسم: القرفصاء، الضغط، عضلة الباي، واللانجز. لكل تمرين زوايا مفصلية محددة، وقواعد فحص لسلامة الظهر والكتف وتوازن الجهتين.")

    # ---------- SLIDE 8: 3-MODE FORM GUIDE ----------
    s8 = prs.slides.add_slide(blank)
    add_slide_chrome(s8, 8, TOTAL_SLIDES, "الدليل الإرشادي", "دليل وضعيات ثلاثي الأنماط لكل تمرين",
                     "ثلاث طرق عرض تفاعلية تساعد المبتدئ على فهم الأداء الصحيح قبل وأثناء التمرين")
    modes = [
        ("1. صور فوتوغرافية واقعية (JPG)", "عرض وضعية البداية والوضعية الصحيحة جنباً إلى جنب بدقة عالية لفهم المحاذاة الحقيقية للجسم.", EMERALD_LIGHT, imgs["squat"]),
        ("2. عروض حركية متكررة (WebP)", "حلقات حركية قصيرة توضّح انتقال الجسم بين النقطتين بحجم خفيف جداً (218 KB فقط للتمارين الأربعة).", BLUE, imgs["bicep"]),
        ("3. مخططات زوايا توضيحية (SVG)", "رسم مبسّط يبرز نقاط المفاصل والزوايا المستهدفة مع نصائح عملية سريعة لتجنّب الأخطاء الشائعة.", AMBER_LIGHT, imgs["squat_svg"]),
    ]
    mw = 3.82
    mg = 0.28
    for i, (mt, md, acc, mp) in enumerate(modes):
        mx = 12.68 - (i + 1) * mw - i * mg
        add_rect(s8, mx, 1.98, mw, 3.85, fill_color=BG_CARD, border_color=acc, border_pt=1.1, adj=0.05)
        add_rect(s8, mx + 0.25, 1.98, mw - 0.5, 0.06, fill_color=acc, rounded=False)
        s8.shapes.add_picture(str(mp), Inches(mx + 0.16), Inches(2.2), width=Inches(mw - 0.32), height=Inches(1.92))
        add_textbox(s8, mx + 0.18, 4.24, mw - 0.36, 0.45, mt, size=12.8, color=acc, bold=True, align=PP_ALIGN.CENTER)
        add_textbox(s8, mx + 0.2, 4.74, mw - 0.4, 0.96, md, size=11.3, color=TEXT_BODY, align=PP_ALIGN.CENTER, line_spacing=1.32)

    add_rect(s8, 0.68, 6.08, 12.0, 0.72, fill_color=BG_CARD_ALT, border_color=BORDER, adj=0.12)
    add_textbox(s8, 0.95, 6.14, 11.46, 0.6,
                "مزايا إضافية:  إمكانية التكبير بضغطة واحدة  •  تبديل فوري بين الأنماط الثلاثة  •  حجم إجمالي خفيف للعروض الحركية: 51–58 KB لكل تمرين",
                size=12, color=TEXT_MAIN, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    add_notes(s8, "إدراكاً لأن المبتدئ قد يحتاج لأكثر من أسلوب لفهم التمرين، وفّرنا ثلاث طرق عرض داخل التطبيق: صور واقعية للبداية والنهاية، عروض WebP حركية خفيفة جداً بإجمالي 218 كيلوبايت، ومخططات SVG توضّح الزوايا المستهدفة، مع إمكانية التكبير بنقرة واحدة.")

    # ---------- SLIDE 9: VOICE, SETS & SQLITE ----------
    s9 = prs.slides.add_slide(blank)
    add_slide_chrome(s9, 9, TOTAL_SLIDES, "تجربة التدريب", "التوجيه الصوتي الفوري ونظام الجولات والراحة",
                     "تحويل التطبيق من عدّاد بسيط إلى جلسة تدريب متكاملة محفوظة محلياً")
    add_image_card(s9, imgs["voice"], 0.7, 1.98, 5.55, 3.86,
                   caption="التوجيه الصوتي الفوري يسمح بالتركيز على التمرين دون النظر المستمر للشاشة")
    add_rect(s9, 0.68, 6.12, 5.58, 0.68, fill_color=EMERALD_DIM, border_color=EMERALD, adj=0.14)
    add_textbox(s9, 0.85, 6.16, 5.25, 0.6,
                "3 أوضاع صوتية سريعة:   صوت + نغمات   |   نغمات فقط   |   كتم الصوت",
                size=11.5, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    blocks9 = [
        ("التوجيه الصوتي بالعربية", "نغمات Web Audio عند كل تكرار ونهاية جولة وعدّ تنازلي للراحة + نطق عربي فوري (Web Speech API) للملاحظات المهمة مثل «انزل أعمق» أو «استقم بظهرك» مع cooldown يمنع الإزعاج.", EMERALD_LIGHT),
        ("نظام الجولات ومؤقّت الراحة", "تحديد عدد الجولات والتكرارات ومدة الراحة قبل البدء، انتقال تلقائي بين الجولات، وأزرار سريعة أثناء الاستراحة لإضافة (+15 ث) أو تخطي الراحة.", BLUE),
        ("سجل الجلسات المحلي (SQLite)", "حفظ التمرين، الجولات، التكرارات، متوسط جودة الأداء، السعرات التقديرية، والمدة — مع ترقية تلقائية آمنة لقواعد البيانات القديمة.", AMBER_LIGHT),
    ]
    for i, (bt, bd, acc) in enumerate(blocks9):
        by = 1.98 + i * 1.62
        add_rect(s9, 6.62, by, 6.06, 1.42, fill_color=BG_CARD, border_color=BORDER, adj=0.07)
        add_rect(s9, 12.6, by + 0.16, 0.08, 1.1, fill_color=acc, rounded=False)
        add_textbox(s9, 6.86, by + 0.16, 5.56, 0.36, bt, size=14, color=acc, bold=True)
        add_textbox(s9, 6.86, by + 0.54, 5.56, 0.78, bd, size=11.6, color=TEXT_BODY, line_spacing=1.32)
    add_notes(s9, "أثناء التمرين لا يستطيع المستخدم قراءة الشاشة، لذا أضفنا توجيهاً صوتياً فورياً بالعربية مع cooldown لمنع التكرار المزعج. كما أضفنا نظام جولات ومؤقت راحة ذكي، وحفظاً تلقائياً لكل جلسة داخل SQLite مع دعم ترقية القواعد القديمة بأمان.")

    # ---------- SLIDE 10: EVALUATION MAE CHART ----------
    s10 = prs.slides.add_slide(blank)
    add_slide_chrome(s10, 10, TOTAL_SLIDES, "التقييم العلمي", "نتائج مقارنة 2D مقابل 3D: دقة قياس الزوايا",
                     "تجربة محاكاة حركية مُتحكَّم بها (40 تجربة: 4 تمارين × 5 زوايا تصوير • seed=42 • σ=0.008 m)")
    add_image_card(s10, imgs["chart_mae"], 0.68, 1.98, 7.65, 4.35, border_color=EMERALD,
                   caption="chart_angle_mae_by_yaw.png — انخفاض خطأ الزاوية MAE عبر جميع زوايا الكاميرا")
    stats10 = [
        ("12.22° ← 2.29°", "متوسط خطأ الزاوية (MAE)", "خفض الخطأ بمقدار 9.93° (تحسّن ~81%)", EMERALD_LIGHT),
        ("36.79° ← 2.24°", "المنظور الأمامي (Yaw 0°)", "ثبات شبه كامل رغم تغيّر زاوية الكاميرا", AMBER_LIGHT),
        ("12.55° ← 2.34°", "زاوية التصوير المائلة (25°)", "تفوّق حاسم في الزوايا الشائعة منزلياً", BLUE),
    ]
    for i, (val, lbl, sub, acc) in enumerate(stats10):
        sy = 1.98 + i * 1.48
        add_rect(s10, 8.62, sy, 4.06, 1.32, fill_color=BG_CARD, border_color=acc, border_pt=1.0, adj=0.08)
        add_textbox(s10, 8.8, sy + 0.14, 3.7, 0.46, val, size=20, color=acc, bold=True, align=PP_ALIGN.CENTER)
        add_textbox(s10, 8.8, sy + 0.60, 3.7, 0.30, lbl, size=12, color=TEXT_MAIN, bold=True, align=PP_ALIGN.CENTER)
        add_textbox(s10, 8.8, sy + 0.90, 3.7, 0.32, sub, size=10.2, color=TEXT_MUTED, align=PP_ALIGN.CENTER)
    add_rect(s10, 0.68, 6.46, 12.0, 0.42, fill_color=BG_CARD_ALT, border_color=BORDER, adj=0.2)
    add_textbox(s10, 0.85, 6.48, 11.66, 0.38,
                "ملاحظة منهجية: هذه النتائج من المحاكاة القياسية في evaluation/results/report.md — وأداة التقييم تدعم أيضاً اختبار فيديوهات حقيقية عبر الخيار --video.",
                size=10.2, color=TEXT_MUTED, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    add_notes(s10, "لاختبار فائدة التتبع ثلاثي الأبعاد علمياً أجرينا 40 تجربة محاكاة متحكَّم بها عبر 5 زوايا تصوير. انخفض متوسط خطأ الزاوية من 12.22 درجة إلى 2.29 درجة، والأهم عند الزاوية الأمامية 0 درجة حيث هبط الخطأ من 36.79 درجة إلى 2.24 درجة فقط. ونوضّح بأمانة أكاديمية أنها نتائج محاكاة أولية قابلة للتوسيع بفيديوهات حقيقية.")

    # ---------- SLIDE 11: EVALUATION TABLE & TESTS ----------
    s11 = prs.slides.add_slide(blank)
    add_slide_chrome(s11, 11, TOTAL_SLIDES, "نتائج تفصيلية", "مقارنة الأداء والسرعة واختبارات الوحدة",
                     "تغطية جميع زوايا الكاميرا مع الحفاظ على استجابة لحظية فائقة السرعة")
    # Native PPTX table (right side)
    tbl_shape = s11.shapes.add_table(6, 5, Inches(6.25), Inches(2.02), Inches(6.42), Inches(3.25))
    tbl = tbl_shape.table
    headers = ["دقة العدّ 3D", "دقة العدّ 2D", "خطأ 3D", "خطأ 2D", "زاوية الكاميرا"]
    rows_data = [
        ["100.0%", "100.0%", "2.24°", "36.79°", "0° (أمامية)"],
        ["100.0%", "100.0%", "2.34°", "12.55°", "25°"],
        ["100.0%", "100.0%", "2.31°", "5.79°", "45°"],
        ["100.0%", "100.0%", "2.29°", "3.45°", "60°"],
        ["100.0%", "100.0%", "2.25°", "2.51°", "75° (جانبية)"],
    ]
    col_widths = [1.18, 1.18, 1.08, 1.18, 1.80]
    for ci, cw_ in enumerate(col_widths):
        tbl.columns[ci].width = Inches(cw_)
    for ci, htext in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = hex_rgb(EMERALD_DIM)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        set_rtl_paragraph(p, align=PP_ALIGN.CENTER, line_spacing=1.1)
        r = p.add_run()
        r.text = htext
        style_run(r, 11, color=EMERALD_LIGHT, bold=True)
    for ri, rdata in enumerate(rows_data, start=1):
        for ci, val in enumerate(rdata):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = hex_rgb(BG_CARD if ri % 2 == 1 else BG_CARD_ALT)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            set_rtl_paragraph(p, align=PP_ALIGN.CENTER, line_spacing=1.1)
            r = p.add_run()
            r.text = val
            clr = EMERALD_LIGHT if ci in (0, 2) else (AMBER_LIGHT if ci == 3 and ri <= 2 else TEXT_MAIN)
            style_run(r, 11.2, color=clr, bold=(ci in (2, 4)))

    # Bottom metrics cards under table
    add_rect(s11, 6.25, 5.48, 3.1, 1.25, fill_color=BG_CARD, border_color=BORDER, adj=0.09)
    add_textbox(s11, 6.4, 5.6, 2.8, 0.42, "0.0188 ms", size=20, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.CENTER)
    add_textbox(s11, 6.4, 6.02, 2.8, 0.56, "زمن تحديث إطار 3D\nمقابل 0.0179 ms في 2D", size=10.5, color=TEXT_BODY, align=PP_ALIGN.CENTER, line_spacing=1.25)
    add_rect(s11, 9.57, 5.48, 3.1, 1.25, fill_color=BG_CARD, border_color=EMERALD, adj=0.09)
    add_textbox(s11, 9.72, 5.6, 2.8, 0.42, "17 / 17", size=20, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.CENTER)
    add_textbox(s11, 9.72, 6.02, 2.8, 0.56, "اختبارات وحدة موثّقة\n(الزوايا، القفزات، التماثل، SQLite)", size=10.5, color=TEXT_BODY, align=PP_ALIGN.CENTER, line_spacing=1.25)

    add_image_card(s11, imgs["chart_rep"], 0.68, 2.02, 5.25, 3.25,
                   caption="chart_rep_accuracy_by_yaw.png — ثبات دقة العدّ 100% في المحاكاة")
    add_rect(s11, 0.68, 5.66, 5.25, 1.07, fill_color=BG_CARD_ALT, border_color=BORDER, adj=0.1)
    add_textbox(s11, 0.88, 5.76, 4.85, 0.34, "جاهز للتجارب الميدانية على فيديوهات حقيقية", size=12, color=AMBER_LIGHT, bold=True)
    add_textbox(s11, 0.88, 6.12, 4.85, 0.5, "python evaluation/benchmark_2d_vs_3d.py --video squat.mp4", size=9.8, color=TEXT_BODY, align=PP_ALIGN.CENTER)
    add_notes(s11, "يلخّص هذا الجدول النتائج عبر جميع زوايا الكاميرا. نلاحظ ثبات خطأ 3D حول 2.2 إلى 2.3 درجة مهما تغيرت الزاوية، مع فارق سرعة شبه معدوم لا يتجاوز 0.0009 ملي ثانية. كما توثق الاختبارات البرمجية في test_exercises.py 17 اختبار وحدة تغطي الحسابات وحفظ وترقية قاعدة البيانات.")

    # ---------- SLIDE 12: NEAR-TERM GRADUATION STEPS ----------
    s12 = prs.slides.add_slide(blank)
    add_slide_chrome(s12, 12, TOTAL_SLIDES, "الخطوات القريبة", "ما تبقّى لاستكمال مرحلة التخرج والتجربة",
                     "أربع إضافات عملية تعزّز القيمة الأكاديمية وتثبت جاهزية النظام للبيئة الحقيقية")
    add_image_card(s12, imgs["nutrition"], 0.7, 2.02, 5.55, 3.88,
                   caption="دمج التغذية الذكية والماكروز مع التدريب الرياضي في خطوة واحدة")
    near = [
        ("1", "التغذية والماكروز", "حاسبة ذكية للسعرات والبروتين والكارب والدهون حسب الوزن والطول والعمر والهدف (تنشيف / تضخيم / ثبات) + جدول وجبات يومي.", EMERALD_LIGHT),
        ("2", "حسابات المتدربين والمدربين", "صفحة دخول تفصل بين المتدرب والمدرب والإدارة، ولوحة للمدرب تعرض تقدم كل متدرب وأكثر الأخطاء تكراراً لديه.", BLUE),
        ("3", "نظام دخول تجريبي (QR)", "بطاقة رقمية تجريبية تُظهر حالة الاشتراك (نشط / منتهي) لإثبات جاهزية الفكرة للصالات الرياضية.", AMBER_LIGHT),
        ("4", "تجربة ميدانية حقيقية", "جمع فيديوهات تمرين فعلية داخل صالة رياضية مع متدربين حقيقيين وتوثيق النتائج وآرائهم في التقرير الأكاديمي.", EMERALD_LIGHT),
    ]
    for i, (num, ht, bd, acc) in enumerate(near):
        ny = 1.98 + i * 1.18
        add_rect(s12, 6.62, ny, 6.06, 1.04, fill_color=BG_CARD, border_color=BORDER, adj=0.1)
        add_rect(s12, 11.98, ny + 0.22, 0.5, 0.6, fill_color=BG_CARD_ALT, border_color=acc, border_pt=1.0, adj=0.2)
        add_textbox(s12, 11.98, ny + 0.22, 0.5, 0.6, num, size=15, color=acc, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_textbox(s12, 6.82, ny + 0.1, 4.98, 0.34, ht, size=13.5, color=TEXT_MAIN, bold=True)
        add_textbox(s12, 6.82, ny + 0.44, 4.98, 0.52, bd, size=10.8, color=TEXT_BODY, line_spacing=1.22)
    add_notes(s12, "خلال المرحلة المتبقية قبل التسليم النهائي سنركز على أربعة محاور: حاسبة التغذية والماكروز، نظام حسابات بسيط للمتدربين والمدربين، عرض تجريبي لبطاقة QR، والأهم تنفيذ تجربة ميدانية على فيديوهات حقيقية لإثراء التقرير النهائي ببيانات واقعية.")

    # ---------- SLIDE 13: FUTURE VISION ----------
    s13 = prs.slides.add_slide(blank)
    add_slide_chrome(s13, 13, TOTAL_SLIDES, "الرؤية المستقبلية", "من أداة تدريب فردية إلى منظومة صالات ذكية",
                     "خارطة التوسع التجاري والعملي لتشغيل النظام داخل الصالات الرياضية الحقيقية")
    add_image_card(s13, imgs["qr"], 0.7, 2.02, 5.45, 3.82,
                   caption="دخول سريع عبر الهاتف وبطاقات الاشتراك الذكية وربط تجربة الصالة كاملة")
    fut_cards = [
        ("الدفع والاشتراكات", "باقات شهرية وسنوية، دفع إلكتروني، تجميد، كوبونات، وتذكير تلقائي قبل الانتهاء."),
        ("تطبيق الموبايل", "تطبيق للرياضيين والمدربين لمتابعة الخطة اليومية، الأرقام القياسية، والدخول السريع."),
        ("تغذية تكيفية", "جداول أسبوعية ببدائل مرنة وتعديل السعرات تلقائياً حسب مجهود التمرين والنوم والخطوات."),
        ("وقاية ذكية من الإصابات", "تنبيه المدرب عند تراجع الأداء أو احتمالية الإجهاد والتواصل مع الأعضاء قبل انقطاعهم."),
        ("التحفيز والالتزام", "تحديات شهرية، شارات إنجاز، تقارير تقدم أسبوعية، وربط الساعات الذكية وقياسات الجسم."),
        ("محطات ذكية (Kiosk)", "شاشات تفاعلية بجانب أجهزة التمرين تمسح حساب المتدرب وتُسجّل جولته تلقائياً."),
    ]
    for i, (ft, fd) in enumerate(fut_cards):
        col = i % 2
        row = i // 2
        fx = 9.7 - col * 3.16
        fy = 2.02 + row * 1.56
        add_rect(s13, fx, fy, 2.96, 1.38, fill_color=BG_CARD, border_color=BORDER, adj=0.08)
        add_rect(s13, fx + 0.2, fy, 2.56, 0.05, fill_color=EMERALD if i % 2 == 0 else BLUE, rounded=False)
        add_textbox(s13, fx + 0.14, fy + 0.16, 2.68, 0.34, ft, size=12.5, color=EMERALD_LIGHT if i % 2 == 0 else BLUE, bold=True)
        add_textbox(s13, fx + 0.14, fy + 0.54, 2.68, 0.72, fd, size=10.5, color=TEXT_BODY, line_spacing=1.28)
    add_notes(s13, "رؤيتنا بعد مشروع التخرج هي تحويل الأداة إلى منصة متكاملة تخدم الصالات الرياضية: اشتراكات ودفع إلكتروني، تطبيق موبايل، برامج تغذية تكيفية، تنبيهات إجهاد ووقاية من الإصابات، نظام تحفيز، ومحطات ذكية بجانب الأجهزة.")

    # ---------- SLIDE 14: CONCLUSION & Q&A ----------
    s14 = prs.slides.add_slide(blank)
    s14.shapes.add_picture(str(imgs["kiosk_closing_bg"]), Inches(0), Inches(0),
                           width=Inches(13.333), height=Inches(7.5))
    add_rect(s14, 0, 0, 13.333, 0.08, fill_color=EMERALD, rounded=False)
    add_rect(s14, 9.85, 1.12, 2.75, 0.4, fill_color=EMERALD_DIM, border_color=EMERALD, border_pt=1.0, adj=0.45)
    add_textbox(s14, 9.85, 1.12, 2.75, 0.4, "الخلاصة والخاتمة",
                size=11.5, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    add_textbox(s14, 5.1, 1.72, 7.5, 0.85, "تدريب أذكى، أدق، وأكثر أماناً",
                size=38, color=TEXT_MAIN, bold=True, align=PP_ALIGN.RIGHT)
    summary_pts = [
        ("دقة علمية مثبتة:", "خفض خطأ قياس الزوايا من 12.22° إلى 2.29° عبر التتبع ثلاثي الأبعاد مع استجابة لحظية."),
        ("تجربة مستخدم متكاملة:", "أدلة واقعية وحركية، توجيه صوتي عربي، نظام جولات ومؤقت راحة، وتطبيق سطح مكتب خاص."),
        ("جاهزية للتطوير التجاري:", "معمارية نظيفة قابلة للتوسع نحو منظومة متكاملة للصالات الرياضية والمحطات الذكية."),
    ]
    add_bullets(s14, 5.4, 2.82, 7.2, 2.15, summary_pts, size=14.2, gap=14)
    add_rect(s14, 5.8, 5.05, 6.8, 1.5, fill_color="#0f172a", border_color=EMERALD, border_pt=1.2, adj=0.08)
    add_textbox(s14, 6.05, 5.22, 6.3, 0.56, "شكراً لحسن استماعكم — نرحب بأسئلتكم وملاحظاتكم",
                size=20, color=TEXT_MAIN, bold=True, align=PP_ALIGN.CENTER)
    add_textbox(s14, 6.05, 5.86, 6.3, 0.42, "المستودع والملفات:  github.com/abdulwahabamernew-art/ai-fitness-coach",
                size=12, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.CENTER)
    add_textbox(s14, 0.65, 7.05, 1.5, 0.3, f"14 / {TOTAL_SLIDES}", size=10, color=EMERALD_LIGHT, bold=True, align=PP_ALIGN.LEFT)
    add_notes(s14, "ختاماً، يثبت المشروع أن الدمج بين الرؤية الحاسوبية ثلاثية الأبعاد وتصميم تجربة مستخدم عربية سهلة ينتج أداة تدريبية عملية وخاصة وقابلة للتوسع. شكراً جزيلاً لحسن استماعكم ويسعدنا الإجابة عن أسئلتكم.")

    # Fix slide 7 card captions so title aligns nicely at far right of each card!
    # We replace the last 8 textboxes on slide 7 (they were slightly swapped visually).
    for sh in list(s7.shapes)[-8:]:
        sp = sh._element
        sp.getparent().remove(sp)
    for (img_p, name, desc), (px, py) in zip(exs, positions):
        add_textbox(s7, px + 3.65, py + 1.77, 2.08, 0.48, name, size=12.4, color=EMERALD_LIGHT, bold=True,
                    align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)
        add_textbox(s7, px + 0.16, py + 1.77, 3.45, 0.48, desc, size=10.1, color=TEXT_BODY,
                    align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.18)

    prs.save(str(out_path))
    print(f"PPTX saved: {out_path} ({out_path.stat().st_size // 1024} KB)")


def build_print_html(imgs: dict[str, pathlib.Path], out_html: pathlib.Path, inline_b64: bool = True):
    """Build pixel-exact 1280x720 RTL HTML slides (for PDF export & visual verification)."""
    def uri(key: str) -> str:
        p = imgs[key]
        return img_data_uri(p) if inline_b64 else p.resolve().as_uri()

    def header(n: int, badge: str, title: str, sub: str = "") -> str:
        sub_html = f'<p class="sub">{html.escape(sub)}</p>' if sub else ""
        return f"""
        <div class="top-bar"></div>
        <div class="chrome">
          <span class="badge">{html.escape(badge)}</span>
          <h1>{html.escape(title)}</h1>
          {sub_html}
        </div>"""

    def footer(n: int) -> str:
        return f"""
        <div class="footer">
          <span>المدرّب الرياضي الذكي — AI Fitness Coach &nbsp;|&nbsp; مشروع تخرج جامعي</span>
          <span class="pg">{n} / {TOTAL_SLIDES}</span>
        </div>"""

    slides_html = []

    # Slide 1
    slides_html.append(f"""
    <section class="slide cover" style="background-image:url('{uri('hero_cover_bg')}')">
      <div class="top-bar"></div>
      <div class="cover-inner">
        <span class="badge">عرض مناقشة مشروع تخرج</span>
        <div class="cover-title">المدرّب الرياضي الذكي</div>
        <div class="cover-en">AI Fitness Coach</div>
        <p class="cover-desc">نظام تحليل تمارين رياضية ثلاثي الأبعاد في الزمن الحقيقي، مع توجيه صوتي عربي فوري وأدلة وضعيات واقعية ونظام جولات ومؤقّت راحة.</p>
        <div class="accent-line"></div>
        <div class="meta-box">
          <div><strong>إعداد الطالب / الفريق:</strong> &nbsp;[اكتب الأسماء هنا]</div>
          <div><strong>إشراف الدكتور:</strong> &nbsp;[اكتب اسم المشرف هنا]</div>
          <div class="meta-link">العام الأكاديمي: 2026 – 2027 &nbsp;|&nbsp; github.com/abdulwahabamernew-art/ai-fitness-coach</div>
        </div>
      </div>
    </section>""")

    # Slide 2
    s2_items = [
        ("1", "أخطاء الوضعية وخطر الإصابات", "المتدرب المبتدئ يصعب عليه اكتشاف تقوّس الظهر أو عدم توازن الركبتين أثناء الأداء الفردي.", "#fbbf24"),
        ("2", "تكلفة المدرب الشخصي ومحدودية التغطية", "لا يمكن توفير متابعة مستمرة لكل متدرب داخل الصالات المزدحمة أو عند التمرين المنزلي.", "#34d399"),
        ("3", "انخفاض دقة التتبّع ثنائي الأبعاد (2D)", "تغيّر زاوية الكاميرا (أمامية أو مائلة) يسبّب خطأً كبيراً في قياس زوايا المفاصل بالأنظمة التقليدية.", "#38bdf8"),
        ("4", "صعوبة قراءة الشاشة أثناء التمرين", "المتدرب يحتاج إلى تنبيهات صوتية فورية وواضحة بدل التوقف المستمر لقراءة الملاحظات.", "#34d399"),
    ]
    s2_cards = "".join(f"""
      <div class="item-card">
        <div class="num-box" style="border-color:{c};color:{c}">{n}</div>
        <div>
          <h3>{h}</h3>
          <p>{b}</p>
        </div>
      </div>""" for n, h, b, c in s2_items)
    slides_html.append(f"""
    <section class="slide">
      {header(2, 'المشكلة والدافع', 'لماذا نحتاج إلى مدرّب رياضي ذكي؟', 'التحديات الواقعية التي يواجهها المتدربون في المنزل والصالات الرياضية')}
      <div class="split">
        <div class="col-list">{s2_cards}</div>
        <div class="img-card">
          <img src="{uri('problem')}" alt="تحديات التدريب الفردي">
          <div class="cap">التدريب الفردي بدون إشراف مباشر قد يرفع احتمالية الأخطاء الحركية والإصابات</div>
        </div>
      </div>
      {footer(2)}
    </section>""")

    # Slide 3
    slides_html.append(f"""
    <section class="slide">
      {header(3, 'الحل والأهداف', 'فكرة المشروع والأهداف الرئيسية', 'مساعد رياضي محلي يحوّل أي كاميرا عادية إلى مدرّب تفاعلي يحمي خصوصية المستخدم')}
      <div class="split">
        <div class="col-list" style="justify-content:flex-start;gap:16px">
          <div class="highlight-box">يعمل المشروع بكاميرا الويب أو عبر رفع فيديو تمرين، ويُعالج كل شيء محلياً على جهاز المستخدم بدون رفع فيديوهات التمرين إلى الإنترنت.</div>
          <ul class="clean-bullets">
            <li><strong>تحليل ثلاثي الأبعاد دقيق:</strong> قياس زوايا المفاصل عبر <code>pose_world_landmarks</code> لتقليل تأثير زاوية التصوير.</li>
            <li><strong>عدّ تكرارات موثوق:</strong> تجاهل الاهتزاز والحركات الناقصة وكشف عدم التماثل بين الجهتين ومراقبة السرعة.</li>
            <li><strong>تجربة عربية سهلة:</strong> واجهة RTL كاملة مع أدلة واقعية وحركية ومخططات وتوجيه صوتي فوري.</li>
            <li><strong>تنظيم الجلسات والتوسع:</strong> نظام جولات ومؤقت راحة وسجل SQLite، مع بنية جاهزة للتحول لمنظومة صالات رياضية.</li>
          </ul>
        </div>
        <div class="img-card">
          <img src="{uri('dumbbell')}" alt="معدات رياضية حقيقية">
          <div class="cap">صورة حقيقية (Wikimedia Commons) — يركّز النظام على التمارين الأساسية عالية الفائدة</div>
        </div>
      </div>
      <div class="kpi-row">
        <div class="kpi"><span class="kv">4</span><span class="kl">تمارين أساسية</span></div>
        <div class="kpi"><span class="kv">3D</span><span class="kl">تتبع ثلاثي الأبعاد</span></div>
        <div class="kpi"><span class="kv">100%</span><span class="kl">معالجة محلية خاصة</span></div>
        <div class="kpi"><span class="kv">RTL</span><span class="kl">واجهة وصوت عربي</span></div>
      </div>
      {footer(3)}
    </section>""")

    # Slide 4
    arch_steps = [
        ("1", "مصدر الفيديو", "كاميرا الويب المباشرة<br>أو رفع ملف فيديو<br>(OpenCV)", "#38bdf8"),
        ("2", "استخراج النقاط 3D", "MediaPipe Pose<br><code>world_landmarks</code><br>ورجوع تلقائي إلى 2D", "#34d399"),
        ("3", "تحليل الزوايا", "حساب زوايا المفاصل<br>تنعيم EMA ومنع القفزات<br>وحارس إطار الكاميرا", "#34d399"),
        ("4", "محرك التمرين", "آلة حالة State Machine<br><code>hold_frames</code> • تماثل<br>مراقبة سرعة التكرار", "#fbbf24"),
        ("5", "العرض والتخزين", "واجهة RTL • نطق عربي<br>الجولات ومؤقت الراحة<br>SQLite + WebView2", "#34d399"),
    ]
    flow_html = ""
    for i, (n, t, d, c) in enumerate(arch_steps):
        flow_html += f"""
        <div class="arch-box" style="border-color:{c}">
          <div class="arch-num" style="border-color:{c};color:{c}">{n}</div>
          <h3>{t}</h3>
          <p>{d}</p>
        </div>"""
        if i < 4:
            flow_html += '<div class="arch-arrow">←</div>'
    slides_html.append(f"""
    <section class="slide">
      {header(4, 'المعمارية والتقنيات', 'معمارية النظام وسير المعالجة', 'خط أنابيب متكامل من التقاط الفيديو حتى التوجيه الفوري وحفظ الجلسات محلياً')}
      <div class="arch-flow">{flow_html}</div>
      <div class="sec-label">المكدس التقني وتنظيم الملفات</div>
      <div class="stack-row">
        <div class="stack-card"><div class="top-accent"></div><h3>الخادم والبث</h3><p>Python 3.11 / 3.12 • FastAPI<br><code>app.py</code> + بث فيديو لحظي</p></div>
        <div class="stack-card"><div class="top-accent"></div><h3>الرؤية الحاسوبية</h3><p>OpenCV • MediaPipe Pose<br><code>pose_engine.py • angles.py</code></p></div>
        <div class="stack-card"><div class="top-accent amber"></div><h3>منطق التمارين والتخزين</h3><p>آلات حالة + SQLite مع ترقية آمنة<br><code>exercises.py • session_store.py</code></p></div>
        <div class="stack-card"><div class="top-accent"></div><h3>الواجهة وسطح المكتب</h3><p>HTML/JS RTL • Web Audio/Speech<br><code>index.html • desktop.py</code></p></div>
      </div>
      {footer(4)}
    </section>""")

    # Slide 5
    slides_html.append(f"""
    <section class="slide">
      {header(5, 'الذكاء الاصطناعي', 'التتبّع ثلاثي الأبعاد ومعالجة زوايا المفاصل', 'كيف يتغلّب pose_world_landmarks على تشوّه المنظور في الكاميرات العادية')}
      <div class="split">
        <div class="col-list">
          <ul class="clean-bullets roomy">
            <li><strong>استخدام <code>pose_world_landmarks</code>:</strong> استخراج إحداثيات ثلاثية الأبعاد بالمتر حول مركز الجسم لتقليل خطأ المنظور الأمامي والمائل.</li>
            <li><strong>رجوع تلقائي آمن إلى 2D:</strong> عند انخفاض وضوح النقاط ثلاثية الأبعاد يعتمد النظام مؤقتاً على 2D لضمان الاستمرارية.</li>
            <li><strong>تنعيم EMA مقاوم للقفزات:</strong> تقليل الاهتزازات العشوائية ورفض القفزات المفاجئة غير الطبيعية في قيم الزوايا.</li>
            <li><strong>التثبيت الزمني (<code>hold_frames</code>):</strong> لا يُسجَّل الانتقال إلى مرحلة جديدة إلا بعد ثبات الوضعية لعدة إطارات.</li>
            <li><strong>حارس إطار الكاميرا وفحص التماثل:</strong> تنبيه المتدرب عند خروج جزء من جسمه أو هبوط جانب أكثر من الآخر.</li>
          </ul>
        </div>
        <div class="col-media">
          <div class="img-card">
            <img src="{uri('mediapipe')}" alt="MediaPipe Pose Landmarker">
            <div class="cap">المصدر: Google / Wikimedia Commons (CC-BY 4.0) — نقاط هيكل الجسم عبر MediaPipe Pose</div>
          </div>
          <div class="highlight-box sm">الفكرة الجوهرية: الإسقاط 2D يتأثر بزاوية وقوف المتدرب، بينما الإحداثيات 3D تحسب الزاوية الفعلية في الفضاء.</div>
        </div>
      </div>
      {footer(5)}
    </section>""")

    # Slide 6
    slides_html.append(f"""
    <section class="slide">
      {header(6, 'واجهة التطبيق', 'واجهة عربية سهلة وتطبيق سطح مكتب مستقل', 'معاينة توضيحية للواجهة الفعلية (static/index.html) مع إحصاءات جلسة تمرين')}
      <div class="split wide-img">
        <div class="side-panel">
          <h3>أبرز مزايا التجربة</h3>
          <ul class="clean-bullets compact">
            <li><strong>تشغيل بدون تيرمنال:</strong> عبر <code>run_desktop.cmd</code> بنافذة Edge WebView2 مستقلة.</li>
            <li><strong>إغلاق نظيف وآمن:</strong> إغلاق النافذة يُوقف الخادم والكاميرا تلقائياً.</li>
            <li><strong>الكاميرا أو الفيديو:</strong> بث مباشر أو رفع ملف فيديو لتحليل التمرين.</li>
            <li><strong>مؤشرات حية واضحة:</strong> التكرارات، الزاوية، مدى الحركة، الجودة، السعرات، و3D/FPS.</li>
            <li><strong>خصوصية محلية كاملة:</strong> لا تُرسَل أي صورة أو فيديو لخوادم خارجية.</li>
          </ul>
        </div>
        <div class="img-card emerald-border">
          <img src="{uri('ui')}" alt="واجهة التطبيق الفعلية">
          <div class="cap">الواجهة الفعلية للمشروع — معاينة توضيحية للبث المباشر وبيانات الأداء</div>
        </div>
      </div>
      {footer(6)}
    </section>""")

    # Slide 7
    exs = [
        ("squat", "القرفصاء (Squat)", "زاوية الركبة • فحص استقامة الظهر وتوازن الركبتين وعدم التماثل"),
        ("pushup", "الضغط (Push-up)", "زاوية المرفق • فحص استقامة الجسم (Plank) وتوازن الذراعين"),
        ("bicep", "عضلة الباي (Bicep Curl)", "زاوية المرفق • فحص ثبات الكتف والجذع ومنع التأرجح"),
        ("lunge", "اللانجز (Lunges)", "زاوية الركبة • فحص توازن الجذع والخطوة وعمق النزول"),
    ]
    ex_grid = "".join(f"""
      <div class="ex-card">
        <img src="{uri(k)}" alt="{n}">
        <div class="ex-meta"><strong>{n}</strong><span>{d}</span></div>
      </div>""" for k, n, d in exs)
    slides_html.append(f"""
    <section class="slide">
      {header(7, 'التمارين المدعومة', 'أربعة تمارين أساسية مدعومة بتحليل شامل', 'صور واقعية توضّح وضعية البداية ونهاية الحركة مع معايير التقييم الخاصة بكل تمرين')}
      <div class="ex-grid">{ex_grid}</div>
      {footer(7)}
    </section>""")

    # Slide 8
    modes = [
        ("1. صور فوتوغرافية واقعية (JPG)", "عرض وضعية البداية والوضعية الصحيحة جنباً إلى جنب بدقة عالية لفهم المحاذاة الحقيقية للجسم.", "#34d399", "squat"),
        ("2. عروض حركية متكررة (WebP)", "حلقات حركية قصيرة توضّح انتقال الجسم بين النقطتين بحجم خفيف جداً (218 KB فقط للتمارين الأربعة).", "#38bdf8", "bicep"),
        ("3. مخططات زوايا توضيحية (SVG)", "رسم مبسّط يبرز نقاط المفاصل والزوايا المستهدفة مع نصائح عملية سريعة لتجنّب الأخطاء الشائعة.", "#fbbf24", "squat_svg"),
    ]
    mode_cards = "".join(f"""
      <div class="mode-card" style="border-color:{c}">
        <div class="mode-top" style="background:{c}"></div>
        <img src="{uri(k)}" alt="{t}">
        <h3 style="color:{c}">{t}</h3>
        <p>{d}</p>
      </div>""" for t, d, c, k in modes)
    slides_html.append(f"""
    <section class="slide">
      {header(8, 'الدليل الإرشادي', 'دليل وضعيات ثلاثي الأنماط لكل تمرين', 'ثلاث طرق عرض تفاعلية تساعد المبتدئ على فهم الأداء الصحيح قبل وأثناء التمرين')}
      <div class="mode-grid">{mode_cards}</div>
      <div class="bottom-strip">مزايا إضافية: &nbsp; إمكانية التكبير بضغطة واحدة &nbsp;•&nbsp; تبديل فوري بين الأنماط الثلاثة &nbsp;•&nbsp; حجم خفيف للعروض الحركية: 51–58 KB لكل تمرين</div>
      {footer(8)}
    </section>""")

    # Slide 9
    slides_html.append(f"""
    <section class="slide">
      {header(9, 'تجربة التدريب', 'التوجيه الصوتي الفوري ونظام الجولات والراحة', 'تحويل التطبيق من عدّاد بسيط إلى جلسة تدريب متكاملة محفوظة محلياً')}
      <div class="split">
        <div class="col-list" style="gap:16px">
          <div class="feature-bar emerald">
            <h3>التوجيه الصوتي بالعربية</h3>
            <p>نغمات Web Audio عند كل تكرار ونهاية جولة وعدّ تنازلي للراحة + نطق عربي فوري (Web Speech API) للملاحظات المهمة مثل «انزل أعمق» أو «استقم بظهرك» مع cooldown يمنع الإزعاج.</p>
          </div>
          <div class="feature-bar blue">
            <h3>نظام الجولات ومؤقّت الراحة</h3>
            <p>تحديد عدد الجولات والتكرارات ومدة الراحة قبل البدء، انتقال تلقائي بين الجولات، وأزرار سريعة أثناء الاستراحة لإضافة (+15 ث) أو تخطي الراحة.</p>
          </div>
          <div class="feature-bar amber">
            <h3>سجل الجلسات المحلي (SQLite)</h3>
            <p>حفظ التمرين، الجولات، التكرارات، متوسط جودة الأداء، السعرات التقديرية، والمدة — مع ترقية تلقائية آمنة لقواعد البيانات القديمة.</p>
          </div>
        </div>
        <div class="col-media">
          <div class="img-card">
            <img src="{uri('voice')}" alt="التوجيه الصوتي أثناء التمرين">
            <div class="cap">التوجيه الصوتي الفوري يسمح بالتركيز على التمرين دون النظر المستمر للشاشة</div>
          </div>
          <div class="highlight-box sm center">3 أوضاع صوتية سريعة: &nbsp; صوت + نغمات &nbsp;|&nbsp; نغمات فقط &nbsp;|&nbsp; كتم الصوت</div>
        </div>
      </div>
      {footer(9)}
    </section>""")

    # Slide 10
    slides_html.append(f"""
    <section class="slide">
      {header(10, 'التقييم العلمي', 'نتائج مقارنة 2D مقابل 3D: دقة قياس الزوايا', 'تجربة محاكاة حركية مُتحكَّم بها (40 تجربة: 4 تمارين × 5 زوايا تصوير • seed=42 • σ=0.008 m)')}
      <div class="split wide-img eval-split">
        <div class="col-stats">
          <div class="stat-card" style="border-color:#10b981">
            <div class="sv" style="color:#34d399">12.22° ← 2.29°</div>
            <div class="sl">متوسط خطأ الزاوية (MAE)</div>
            <div class="ss">خفض الخطأ بمقدار 9.93° (تحسّن ~81%)</div>
          </div>
          <div class="stat-card" style="border-color:#f59e0b">
            <div class="sv" style="color:#fbbf24">36.79° ← 2.24°</div>
            <div class="sl">المنظور الأمامي (Yaw 0°)</div>
            <div class="ss">ثبات شبه كامل رغم تغيّر زاوية الكاميرا</div>
          </div>
          <div class="stat-card" style="border-color:#38bdf8">
            <div class="sv" style="color:#38bdf8">12.55° ← 2.34°</div>
            <div class="sl">زاوية التصوير المائلة (25°)</div>
            <div class="ss">تفوّق حاسم في الزوايا الشائعة منزلياً</div>
          </div>
        </div>
        <div class="img-card emerald-border">
          <img class="chart-mae-img" src="{uri('chart_mae')}" alt="مقارنة خطأ الزاوية MAE">
          <div class="cap">chart_angle_mae_by_yaw.png — انخفاض خطأ الزاوية MAE عبر جميع زوايا الكاميرا</div>
        </div>
      </div>
      <div class="bottom-strip muted">ملاحظة منهجية: هذه النتائج من المحاكاة القياسية في <code>evaluation/results/report.md</code> — وأداة التقييم تدعم أيضاً اختبار فيديوهات حقيقية عبر الخيار <code>--video</code>.</div>
      {footer(10)}
    </section>""")

    # Slide 11
    slides_html.append(f"""
    <section class="slide">
      {header(11, 'نتائج تفصيلية', 'مقارنة الأداء والسرعة واختبارات الوحدة', 'تغطية جميع زوايا الكاميرا مع الحفاظ على استجابة لحظية فائقة السرعة')}
      <div class="split">
        <div class="col-table">
          <table class="eval-tbl">
            <thead>
              <tr><th>زاوية الكاميرا</th><th>خطأ 2D</th><th>خطأ 3D</th><th>دقة العدّ 2D</th><th>دقة العدّ 3D</th></tr>
            </thead>
            <tbody>
              <tr><td><strong>0° (أمامية)</strong></td><td class="warn">36.79°</td><td class="ok">2.24°</td><td>100.0%</td><td class="ok">100.0%</td></tr>
              <tr><td><strong>25°</strong></td><td class="warn">12.55°</td><td class="ok">2.34°</td><td>100.0%</td><td class="ok">100.0%</td></tr>
              <tr><td><strong>45°</strong></td><td>5.79°</td><td class="ok">2.31°</td><td>100.0%</td><td class="ok">100.0%</td></tr>
              <tr><td><strong>60°</strong></td><td>3.45°</td><td class="ok">2.29°</td><td>100.0%</td><td class="ok">100.0%</td></tr>
              <tr><td><strong>75° (جانبية)</strong></td><td>2.51°</td><td class="ok">2.25°</td><td>100.0%</td><td class="ok">100.0%</td></tr>
            </tbody>
          </table>
          <div class="mini-kpis">
            <div class="mini-kpi"><strong>17 / 17</strong><span>اختبارات وحدة موثّقة<br>(الزوايا، القفزات، التماثل، SQLite)</span></div>
            <div class="mini-kpi"><strong>0.0188 ms</strong><span>زمن تحديث إطار 3D<br>مقابل 0.0179 ms في 2D</span></div>
          </div>
        </div>
        <div class="col-media">
          <div class="img-card">
            <img src="{uri('chart_rep')}" alt="دقة عد التكرارات">
            <div class="cap">chart_rep_accuracy_by_yaw.png — ثبات دقة العدّ 100% في المحاكاة</div>
          </div>
          <div class="cmd-box">
            <strong>جاهز للتجارب الميدانية على فيديوهات حقيقية</strong>
            <code>python evaluation/benchmark_2d_vs_3d.py --video squat.mp4</code>
          </div>
        </div>
      </div>
      {footer(11)}
    </section>""")

    # Slide 12
    near_items = [
        ("1", "التغذية والماكروز", "حاسبة ذكية للسعرات والبروتين والكارب والدهون حسب الوزن والطول والعمر والهدف (تنشيف / تضخيم / ثبات) + جدول وجبات يومي.", "#34d399"),
        ("2", "حسابات المتدربين والمدربين", "صفحة دخول تفصل بين المتدرب والمدرب والإدارة، ولوحة للمدرب تعرض تقدم كل متدرب وأكثر الأخطاء تكراراً لديه.", "#38bdf8"),
        ("3", "نظام دخول تجريبي (QR)", "بطاقة رقمية تجريبية تُظهر حالة الاشتراك (نشط / منتهي) لإثبات جاهزية الفكرة للصالات الرياضية.", "#fbbf24"),
        ("4", "تجربة ميدانية حقيقية", "جمع فيديوهات تمرين فعلية داخل صالة رياضية مع متدربين حقيقيين وتوثيق النتائج وآرائهم في التقرير الأكاديمي.", "#34d399"),
    ]
    near_html = "".join(f"""
      <div class="item-card">
        <div class="num-box" style="border-color:{c};color:{c}">{n}</div>
        <div><h3>{h}</h3><p>{b}</p></div>
      </div>""" for n, h, b, c in near_items)
    slides_html.append(f"""
    <section class="slide">
      {header(12, 'الخطوات القريبة', 'ما تبقّى لاستكمال مرحلة التخرج والتجربة', 'أربع إضافات عملية تعزّز القيمة الأكاديمية وتثبت جاهزية النظام للبيئة الحقيقية')}
      <div class="split">
        <div class="col-list">{near_html}</div>
        <div class="img-card">
          <img src="{uri('nutrition')}" alt="التغذية الصحية والماكروز">
          <div class="cap">دمج التغذية الذكية والماكروز مع التدريب الرياضي في خطوة واحدة</div>
        </div>
      </div>
      {footer(12)}
    </section>""")

    # Slide 13
    fut = [
        ("الدفع والاشتراكات", "باقات شهرية وسنوية، دفع إلكتروني، تجميد، كوبونات، وتذكير تلقائي قبل الانتهاء.", "#34d399"),
        ("تطبيق الموبايل", "تطبيق للرياضيين والمدربين لمتابعة الخطة اليومية، الأرقام القياسية، والدخول السريع.", "#38bdf8"),
        ("تغذية تكيفية", "جداول أسبوعية ببدائل مرنة وتعديل السعرات تلقائياً حسب مجهود التمرين والنوم والخطوات.", "#34d399"),
        ("وقاية ذكية من الإصابات", "تنبيه المدرب عند تراجع الأداء أو احتمالية الإجهاد والتواصل مع الأعضاء قبل انقطاعهم.", "#38bdf8"),
        ("التحفيز والالتزام", "تحديات شهرية، شارات إنجاز، تقارير تقدم أسبوعية، وربط الساعات الذكية وقياسات الجسم.", "#34d399"),
        ("محطات ذكية (Kiosk)", "شاشات تفاعلية بجانب أجهزة التمرين تمسح حساب المتدرب وتُسجّل جولته تلقائياً.", "#38bdf8"),
    ]
    fut_html = "".join(f"""
      <div class="fut-card">
        <div class="mode-top" style="background:{c}"></div>
        <h3 style="color:{c}">{t}</h3>
        <p>{d}</p>
      </div>""" for t, d, c in fut)
    slides_html.append(f"""
    <section class="slide">
      {header(13, 'الرؤية المستقبلية', 'من أداة تدريب فردية إلى منظومة صالات ذكية', 'خارطة التوسع التجاري والعملي لتشغيل النظام داخل الصالات الرياضية الحقيقية')}
      <div class="split">
        <div class="fut-grid">{fut_html}</div>
        <div class="img-card">
          <img src="{uri('qr')}" alt="الدخول الذكي QR للصالة الرياضية">
          <div class="cap">دخول سريع عبر الهاتف وبطاقات الاشتراك الذكية وربط تجربة الصالة كاملة</div>
        </div>
      </div>
      {footer(13)}
    </section>""")

    # Slide 14
    slides_html.append(f"""
    <section class="slide cover" style="background-image:url('{uri('kiosk_closing_bg')}')">
      <div class="top-bar"></div>
      <div class="cover-inner closing">
        <span class="badge">الخلاصة والخاتمة</span>
        <div class="cover-title" style="font-size:44px">تدريب أذكى، أدق، وأكثر أماناً</div>
        <ul class="clean-bullets closing-list">
          <li><strong>دقة علمية مثبتة:</strong> خفض خطأ قياس الزوايا من 12.22° إلى 2.29° عبر التتبع ثلاثي الأبعاد مع استجابة لحظية.</li>
          <li><strong>تجربة مستخدم متكاملة:</strong> أدلة واقعية وحركية، توجيه صوتي عربي، نظام جولات ومؤقت راحة، وتطبيق سطح مكتب خاص.</li>
          <li><strong>جاهزية للتطوير التجاري:</strong> معمارية نظيفة قابلة للتوسع نحو منظومة متكاملة للصالات الرياضية والمحطات الذكية.</li>
        </ul>
        <div class="qa-box">
          <div class="qa-title">شكراً لحسن استماعكم — نرحب بأسئلتكم وملاحظاتكم</div>
          <div class="qa-link">github.com/abdulwahabamernew-art/ai-fitness-coach</div>
        </div>
      </div>
      <div class="footer cover-footer"><span></span><span class="pg">14 / {TOTAL_SLIDES}</span></div>
    </section>""")

    css = """
    @import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&display=swap');
    * { box-sizing: border-box; margin: 0; padding: 0; }
    @page { size: 1280px 720px; margin: 0; }
    body { background: #050911; font-family: 'Cairo', 'Segoe UI', Tahoma, sans-serif; color: #f8fafc; direction: rtl; }
    .slide {
      width: 1280px; height: 720px; position: relative; overflow: hidden;
      background: radial-gradient(circle at 12% 10%, #112238 0%, #0b1120 55%, #090e1b 100%);
      padding: 28px 60px 56px; page-break-after: always; break-after: page;
      display: flex; flex-direction: column;
    }
    .slide.cover { background-size: cover; background-position: center; padding: 54px 66px; justify-content: center; }
    .top-bar { position: absolute; top: 0; left: 0; right: 0; height: 6px; background: linear-gradient(90deg, #059669, #10b981, #34d399); }
    .badge {
      display: inline-block; padding: 4px 18px; border-radius: 999px;
      background: rgba(16,185,129,0.14); border: 1px solid #10b981;
      color: #34d399; font-size: 13px; font-weight: 700; margin-bottom: 10px;
    }
    .chrome h1 { font-size: 32px; font-weight: 800; line-height: 1.2; color: #f8fafc; }
    .chrome .sub { font-size: 15px; color: #94a3b8; margin-top: 3px; margin-bottom: 18px; }
    .cover-inner { max-width: 680px; z-index: 2; }
    .cover-title { font-size: 54px; font-weight: 800; line-height: 1.15; margin-top: 8px; }
    .cover-en { font-size: 28px; font-weight: 700; color: #34d399; margin-top: 4px; direction: ltr; text-align: right; }
    .cover-desc { font-size: 19px; color: #cbd5e1; line-height: 1.65; margin-top: 18px; }
    .accent-line { width: 220px; height: 5px; background: #10b981; border-radius: 4px; margin: 22px 0; }
    .meta-box {
      background: rgba(15,23,42,0.86); border: 1px solid #24344d; border-radius: 14px;
      padding: 16px 22px; font-size: 15.5px; line-height: 1.85; color: #e2e8f0;
    }
    .meta-link { color: #34d399; font-size: 13.5px; margin-top: 4px; font-weight: 600; direction: ltr; text-align: right; }
    .split { display: grid; grid-template-columns: 1.06fr 0.94fr; gap: 28px; flex: 1; align-items: center; min-height: 0; }
    .split.wide-img { grid-template-columns: 0.52fr 1fr; gap: 24px; }
    .col-list { display: flex; flex-direction: column; gap: 13px; }
    .col-media { display: flex; flex-direction: column; gap: 14px; }
    .img-card {
      background: #111b2e; border: 1px solid #24344d; border-radius: 14px; padding: 8px;
      box-shadow: 0 18px 40px rgba(0,0,0,0.4);
    }
    .img-card.emerald-border { border-color: rgba(16,185,129,0.65); }
    .img-card img { width: 100%; height: auto; border-radius: 9px; display: block; object-fit: cover; }
    .img-card .cap { text-align: center; font-size: 12px; color: #94a3b8; padding: 8px 6px 2px; }
    .item-card {
      background: #111b2e; border: 1px solid #24344d; border-radius: 13px;
      padding: 13px 16px; display: flex; gap: 14px; align-items: flex-start;
    }
    .num-box {
      min-width: 42px; height: 42px; border-radius: 10px; background: #16233a;
      border: 1.5px solid #10b981; color: #34d399; font-weight: 800; font-size: 20px;
      display: flex; align-items: center; justify-content: center; margin-top: 2px;
    }
    .item-card h3 { font-size: 16px; font-weight: 700; color: #f8fafc; margin-bottom: 3px; }
    .item-card p { font-size: 13.5px; color: #cbd5e1; line-height: 1.5; }
    .highlight-box {
      background: rgba(16,185,129,0.12); border: 1.2px solid #10b981; border-radius: 12px;
      padding: 14px 18px; font-size: 15px; font-weight: 700; line-height: 1.65; color: #f8fafc;
    }
    .highlight-box.sm { font-size: 13.5px; padding: 11px 15px; line-height: 1.55; }
    .highlight-box.center { text-align: center; color: #34d399; }
    .clean-bullets { list-style: none; display: flex; flex-direction: column; gap: 13px; font-size: 15px; color: #cbd5e1; line-height: 1.55; }
    .clean-bullets.roomy { gap: 16px; font-size: 15.5px; }
    .clean-bullets.compact { gap: 12px; font-size: 14px; }
    .clean-bullets li { position: relative; padding-right: 20px; }
    .clean-bullets li::before { content: "●"; position: absolute; right: 0; top: 1px; color: #34d399; font-size: 12px; }
    .clean-bullets strong { color: #f8fafc; }
    code { font-family: 'DejaVu Sans Mono', monospace; background: rgba(15,23,42,0.85); color: #6ee7b7; padding: 1px 6px; border-radius: 5px; font-size: 0.88em; direction: ltr; unicode-bidi: embed; }
    .kpi-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-top: 16px; }
    .kpi { background: #111b2e; border: 1px solid #24344d; border-radius: 12px; padding: 10px 16px; display: flex; align-items: center; justify-content: center; gap: 12px; }
    .kv { font-size: 24px; font-weight: 800; color: #34d399; }
    .kl { font-size: 14px; font-weight: 700; color: #e2e8f0; }
    .arch-flow { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 18px; }
    .arch-box {
      flex: 1; height: 222px; background: #111b2e; border: 1.5px solid #10b981; border-radius: 14px;
      padding: 16px 12px; text-align: center; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px;
    }
    .arch-num { width: 34px; height: 34px; border-radius: 50%; border: 1.5px solid #10b981; background: #16233a; display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 15px; }
    .arch-box h3 { font-size: 16px; font-weight: 800; color: #f8fafc; }
    .arch-box p { font-size: 13px; color: #cbd5e1; line-height: 1.55; }
    .arch-arrow { color: #10b981; font-size: 28px; font-weight: 800; }
    .sec-label { font-size: 17px; font-weight: 800; color: #34d399; margin: 28px 0 12px; }
    .stack-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 18px; }
    .stack-card { background: #16233a; border: 1px solid #24344d; border-radius: 13px; padding: 18px 14px 20px; text-align: center; position: relative; overflow: hidden; }
    .top-accent { position: absolute; top: 0; left: 16px; right: 16px; height: 4px; background: #10b981; border-radius: 0 0 4px 4px; }
    .top-accent.amber { background: #f59e0b; }
    .stack-card h3 { font-size: 16px; font-weight: 800; margin-bottom: 8px; color: #f8fafc; }
    .stack-card p { font-size: 13px; color: #cbd5e1; line-height: 1.6; }
    .side-panel { background: #111b2e; border: 1px solid #24344d; border-radius: 14px; padding: 22px 20px; height: 100%; display: flex; flex-direction: column; justify-content: center; }
    .side-panel h3 { font-size: 19px; color: #34d399; font-weight: 800; margin-bottom: 16px; }
    .ex-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; flex: 1; }
    .ex-card { background: #111b2e; border: 1px solid #24344d; border-radius: 14px; padding: 10px; display: flex; flex-direction: column; gap: 8px; }
    .ex-card img { width: 100%; height: 184px; object-fit: contain; background: #1d1f21; border-radius: 9px; display: block; }
    .ex-meta { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 2px 6px; }
    .ex-meta strong { font-size: 15px; color: #34d399; white-space: nowrap; }
    .ex-meta span { font-size: 12.5px; color: #cbd5e1; }
    .mode-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 22px; flex: 1; align-items: stretch; }
    .mode-card { background: #111b2e; border: 1.3px solid #24344d; border-radius: 14px; padding: 16px 14px; position: relative; overflow: hidden; display: flex; flex-direction: column; text-align: center; }
    .mode-top { position: absolute; top: 0; left: 0; right: 0; height: 5px; }
    .mode-card img { width: 100%; height: 192px; object-fit: contain; background: #161b22; border-radius: 9px; margin-top: 8px; }
    .mode-card h3 { font-size: 17px; font-weight: 800; margin: 16px 0 8px; }
    .mode-card p { font-size: 14px; color: #cbd5e1; line-height: 1.6; }
    .bottom-strip { margin-top: 12px; background: #16233a; border: 1px solid #24344d; border-radius: 10px; padding: 9px 18px; text-align: center; font-size: 13.5px; font-weight: 700; color: #e2e8f0; }
    .bottom-strip.muted { font-size: 12px; font-weight: 600; color: #94a3b8; }
    .feature-bar { background: #111b2e; border: 1px solid #24344d; border-right: 5px solid #10b981; border-radius: 13px; padding: 18px 20px; }
    .feature-bar.blue { border-right-color: #38bdf8; }
    .feature-bar.amber { border-right-color: #f59e0b; }
    .feature-bar h3 { font-size: 18px; font-weight: 800; margin-bottom: 6px; color: #34d399; }
    .feature-bar.blue h3 { color: #38bdf8; }
    .feature-bar.amber h3 { color: #fbbf24; }
    .feature-bar p { font-size: 14px; color: #cbd5e1; line-height: 1.6; }
    .eval-split { align-items: center; }
    .chart-mae-img { max-height: 392px; width: 100%; object-fit: contain; background: #0b1220; }
    .col-stats { display: flex; flex-direction: column; gap: 12px; }
    .stat-card { background: #111b2e; border: 1.3px solid #24344d; border-radius: 14px; padding: 14px 12px; text-align: center; }
    .sv { font-size: 25px; font-weight: 800; direction: ltr; }
    .sl { font-size: 14.5px; font-weight: 700; color: #f8fafc; margin-top: 3px; }
    .ss { font-size: 12px; color: #94a3b8; margin-top: 2px; }
    .col-table { display: flex; flex-direction: column; gap: 18px; }
    .eval-tbl { width: 100%; border-collapse: collapse; border-radius: 12px; overflow: hidden; border: 1px solid #24344d; font-size: 14.5px; }
    .eval-tbl th { background: rgba(16,185,129,0.16); color: #34d399; padding: 12px 10px; font-weight: 800; border-bottom: 1px solid #24344d; }
    .eval-tbl td { background: #111b2e; padding: 13px 10px; text-align: center; border-bottom: 1px solid #1e293b; color: #e2e8f0; direction: ltr; }
    .eval-tbl tr:nth-child(even) td { background: #16233a; }
    .eval-tbl td:first-child { direction: rtl; }
    .eval-tbl td.ok { color: #34d399; font-weight: 800; }
    .eval-tbl td.warn { color: #fbbf24; font-weight: 700; }
    .mini-kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
    .mini-kpi { background: #111b2e; border: 1px solid #24344d; border-radius: 12px; padding: 14px; text-align: center; }
    .mini-kpi strong { display: block; font-size: 26px; color: #34d399; direction: ltr; }
    .mini-kpi span { font-size: 12.5px; color: #cbd5e1; line-height: 1.45; }
    .cmd-box { background: #16233a; border: 1px solid #24344d; border-radius: 12px; padding: 12px 14px; text-align: center; }
    .cmd-box strong { display: block; font-size: 13.5px; color: #fbbf24; margin-bottom: 6px; }
    .cmd-box code { display: inline-block; font-size: 12px; padding: 4px 10px; }
    .fut-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
    .fut-card { background: #111b2e; border: 1px solid #24344d; border-radius: 13px; padding: 16px 14px 14px; position: relative; overflow: hidden; }
    .fut-card h3 { font-size: 16px; font-weight: 800; margin-bottom: 6px; }
    .fut-card p { font-size: 13px; color: #cbd5e1; line-height: 1.5; }
    .closing { max-width: 720px; }
    .closing-list {
      margin: 18px 0 22px; font-size: 16.5px; gap: 14px;
      background: rgba(9,14,27,0.72); border: 1px solid rgba(36,52,77,0.9);
      border-radius: 14px; padding: 18px 22px; backdrop-filter: blur(6px);
    }
    .qa-box { background: rgba(15,23,42,0.92); border: 1.5px solid #10b981; border-radius: 14px; padding: 18px 26px; text-align: center; }
    .qa-title { font-size: 24px; font-weight: 800; color: #f8fafc; }
    .qa-link { font-size: 15px; color: #34d399; font-weight: 700; margin-top: 8px; direction: ltr; }
    .footer {
      position: absolute; bottom: 16px; left: 60px; right: 60px;
      border-top: 1px solid #24344d; padding-top: 8px;
      display: flex; justify-content: space-between; align-items: center;
      font-size: 12px; color: #94a3b8;
    }
    .footer.cover-footer { border-top: none; }
    .footer .pg { color: #34d399; font-weight: 800; direction: ltr; }
    """

    doc = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8">
  <title>المدرّب الرياضي الذكي — العرض التقديمي</title>
  <style>{css}</style>
</head>
<body>
{''.join(slides_html)}
</body>
</html>"""
    out_html.write_text(doc, encoding="utf-8")
    print(f"HTML saved: {out_html} ({out_html.stat().st_size // 1024} KB)")


def export_pdf_and_previews(html_path: pathlib.Path, pdf_path: pathlib.Path):
    from playwright.sync_api import sync_playwright
    preview_dir = TMP_CROPS / "previews"
    preview_dir.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        page = b.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        page.evaluate("() => document.fonts.ready")
        page.wait_for_timeout(800)
        page.pdf(path=str(pdf_path), width="1280px", height="720px",
                 print_background=True, margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        # Capture PNG previews of key slides for visual QA
        slides = page.locator("section.slide")
        count = slides.count()
        for idx in range(count):
            el = slides.nth(idx)
            el.scroll_into_view_if_needed()
            if idx in (0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13):
                el.screenshot(path=str(preview_dir / f"slide_{idx+1:02d}.png"))
        b.close()
    print(f"PDF saved: {pdf_path} ({pdf_path.stat().st_size // 1024} KB), {count} slides")


def main():
    PRES_DIR.mkdir(parents=True, exist_ok=True)
    imgs = build_assets()
    pptx_out = PRES_DIR / "AI_Fitness_Coach_Presentation_AR.pptx"
    html_out = PRES_DIR / "slides_print.html"
    pdf_out = PRES_DIR / "AI_Fitness_Coach_Presentation_AR.pdf"
    build_pptx(imgs, pptx_out)
    build_print_html(imgs, html_out, inline_b64=True)
    export_pdf_and_previews(html_out, pdf_out)


if __name__ == "__main__":
    main()
