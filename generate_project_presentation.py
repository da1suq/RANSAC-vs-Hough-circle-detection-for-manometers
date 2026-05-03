from __future__ import annotations

import glob
import zipfile
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import load_workbook
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(r"c:\Users\ARDOOR GAMING\Desktop\Проект CV")
REF_PPTX = ROOT / "СамГТУ АРМ для поверки.pptx"
ARCHIVE_DIR = ROOT / "archive-2026-04-21_15-33-32" / "archive"
RESULTS_DIR = ROOT / "results"
ANALYSIS_XLSX = ROOT / "analysis_results_1_ru.xlsx"
OUT_PPTX = ROOT / "Презентация_проект_поверка_манометров_v2.pptx"
ASSETS_DIR = ROOT / "_ppt_assets_v2"


BG = RGBColor(249, 250, 252)
CARD = RGBColor(255, 255, 255)
ACCENT = RGBColor(28, 137, 172)
ACCENT_2 = RGBColor(242, 98, 75)
TEXT = RGBColor(35, 41, 70)
SUBTEXT = RGBColor(95, 103, 128)


def extract_reference_logos() -> list[Path]:
    ASSETS_DIR.mkdir(exist_ok=True)
    logos: list[Path] = []
    with zipfile.ZipFile(REF_PPTX) as zf:
        for media_name in ("ppt/media/image1.png", "ppt/media/image2.png"):
            out = ASSETS_DIR / Path(media_name).name
            out.write_bytes(zf.read(media_name))
            logos.append(out)
    return logos


def load_metrics() -> dict[str, float]:
    ws = load_workbook(ANALYSIS_XLSX, data_only=True).active
    rows = list(ws.iter_rows(min_row=2, values_only=True))

    err_r = [r[20] for r in rows if isinstance(r[20], (int, float))]
    err_h = [r[21] for r in rows if isinstance(r[21], (int, float))]
    t_r = [r[10] for r in rows if isinstance(r[10], (int, float))]
    t_h = [r[15] for r in rows if isinstance(r[15], (int, float))]

    er_sorted = sorted(err_r)
    eh_sorted = sorted(err_h)

    er_trim = [x for x in err_r if x <= 0.2]
    eh_trim = [x for x in err_h if x <= 0.2]

    return {
        "n": len(rows),
        "med_err_r": float(er_sorted[len(er_sorted) // 2]),
        "med_err_h": float(eh_sorted[len(eh_sorted) // 2]),
        "mean_time_r": float(sum(t_r) / len(t_r)),
        "mean_time_h": float(sum(t_h) / len(t_h)),
        "mean_trim_r": float(sum(er_trim) / len(er_trim)),
        "mean_trim_h": float(sum(eh_trim) / len(eh_trim)),
    }


def build_charts(metrics: dict[str, float]) -> dict[str, Path]:
    ASSETS_DIR.mkdir(exist_ok=True)
    chart_paths = {
        "error": ASSETS_DIR / "chart_error.png",
        "time": ASSETS_DIR / "chart_time.png",
    }

    plt.style.use("seaborn-v0_8-whitegrid")

    # Error chart
    fig, ax = plt.subplots(figsize=(6.6, 3.4), dpi=180)
    labels = ["Медианная\nошибка", "Средняя ошибка\nбез выбросов"]
    ransac = [metrics["med_err_r"], metrics["mean_trim_r"]]
    hough = [metrics["med_err_h"], metrics["mean_trim_h"]]
    x = np.arange(len(labels))
    width = 0.34
    ax.bar(x - width / 2, ransac, width, label="RANSAC", color="#1C89AC")
    ax.bar(x + width / 2, hough, width, label="Hough", color="#F2624B")
    ax.set_title("Сравнение точности", fontsize=12, weight="bold")
    ax.set_ylabel("Абсолютная ошибка (ед. давления)")
    ax.set_xticks(x, labels)
    ax.legend()
    plt.tight_layout()
    fig.savefig(chart_paths["error"], bbox_inches="tight")
    plt.close(fig)

    # Time chart
    fig, ax = plt.subplots(figsize=(4.8, 3.2), dpi=180)
    names = ["RANSAC", "Hough"]
    times = [metrics["mean_time_r"], metrics["mean_time_h"]]
    ax.bar(names, times, color=["#1C89AC", "#F2624B"])
    ax.set_title("Среднее время обработки", fontsize=12, weight="bold")
    ax.set_ylabel("мс")
    for i, val in enumerate(times):
        ax.text(i, val + 0.3, f"{val:.1f}", ha="center", fontsize=10)
    plt.tight_layout()
    fig.savefig(chart_paths["time"], bbox_inches="tight")
    plt.close(fig)
    return chart_paths


def setup_slide(slide, title: str, logos: list[Path]) -> None:
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = BG
    bg.line.fill.background()

    header = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.2), Inches(0.15), Inches(12.95), Inches(0.92))
    header.fill.solid()
    header.fill.fore_color.rgb = CARD
    header.line.color.rgb = RGBColor(224, 229, 238)

    if logos:
        slide.shapes.add_picture(str(logos[0]), Inches(0.42), Inches(0.24), height=Inches(0.70))
    if len(logos) > 1:
        slide.shapes.add_picture(str(logos[1]), Inches(11.95), Inches(0.24), height=Inches(0.70))

    box = slide.shapes.add_textbox(Inches(1.35), Inches(0.30), Inches(10.6), Inches(0.5))
    p = box.text_frame.paragraphs[0]
    p.text = title
    p.font.name = "Arial"
    p.font.size = Pt(22)
    p.font.bold = True
    p.font.color.rgb = TEXT
    p.alignment = PP_ALIGN.CENTER


def add_card(slide, x: float, y: float, w: float, h: float, title: str, text: str) -> None:
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = CARD
    shape.line.color.rgb = RGBColor(227, 232, 241)

    tf = shape.text_frame
    tf.clear()
    p1 = tf.paragraphs[0]
    p1.text = title
    p1.font.name = "Arial"
    p1.font.bold = True
    p1.font.size = Pt(16)
    p1.font.color.rgb = TEXT
    p1.space_after = Pt(8)
    p2 = tf.add_paragraph()
    p2.text = text
    p2.font.name = "Arial"
    p2.font.size = Pt(13)
    p2.font.color.rgb = SUBTEXT


def add_bullets(slide, items: list[str], x: float, y: float, w: float, h: float, size: int = 18) -> None:
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = f"• {item}"
        p.font.name = "Arial"
        p.font.size = Pt(size)
        p.font.color.rgb = TEXT
        p.space_after = Pt(10)


def add_method_slide(slide, title: str, principle: list[str], pipeline: list[str], image: Path | None) -> None:
    add_card(slide, 0.45, 1.35, 6.2, 5.7, title, "")
    add_bullets(slide, principle, 0.75, 1.95, 5.6, 2.2, size=15)
    add_card(slide, 0.45, 4.2, 6.2, 2.85, "Как работает по шагам", "")
    add_bullets(slide, pipeline, 0.75, 4.75, 5.6, 2.0, size=14)

    if image and image.exists():
        add_card(slide, 6.95, 1.35, 5.95, 5.7, "Пример результата на реальном кадре", "")
        slide.shapes.add_picture(str(image), Inches(7.2), Inches(2.05), width=Inches(5.45), height=Inches(4.75))


def make_presentation() -> None:
    logos = extract_reference_logos()
    metrics = load_metrics()
    charts = build_charts(metrics)
    archive_images = [Path(p) for p in sorted(glob.glob(str(ARCHIVE_DIR / "*.jpg")))]
    ransac_examples = [Path(p) for p in sorted(glob.glob(str(RESULTS_DIR / "RANSAC" / "*.png")))]
    hough_examples = [Path(p) for p in sorted(glob.glob(str(RESULTS_DIR / "hough" / "*.png")))]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    layout = prs.slide_layouts[6]

    # 1 титул
    s1 = prs.slides.add_slide(layout)
    setup_slide(s1, "Автоматическая поверка железнодорожных манометров", logos)
    add_card(s1, 0.55, 1.45, 8.3, 3.4, "Тема", "Сравнение алгоритмов компьютерного зрения для считывания показаний манометров в составе АРМ")
    add_card(s1, 0.55, 4.95, 8.3, 1.95, "Организация", "Самарский государственный технический университет\nЛаборатория разработки измерительных систем")
    if archive_images:
        s1.shapes.add_picture(str(archive_images[0]), Inches(9.1), Inches(1.45), width=Inches(3.9), height=Inches(5.45))

    # 2 что за проект
    s2 = prs.slides.add_slide(layout)
    setup_slide(s2, "О проекте и контексте работ", logos)
    add_bullets(
        s2,
        [
            "В университете разрабатывается установка АРМ для автоматической поверки железнодорожных манометров",
            "Проект включает механическую часть стенда, систему подачи давления и программный модуль распознавания",
            "Наша часть работ: проверить, какие CV-методы стабильно определяют центр, окружность и показание стрелки",
        ],
        0.75,
        1.55,
        7.3,
        4.2,
    )
    if len(archive_images) >= 3:
        s2.shapes.add_picture(str(archive_images[1]), Inches(8.2), Inches(1.55), width=Inches(4.7), height=Inches(2.5))
        s2.shapes.add_picture(str(archive_images[2]), Inches(8.2), Inches(4.2), width=Inches(4.7), height=Inches(2.5))

    # 3 цели и задачи
    s3 = prs.slides.add_slide(layout)
    setup_slide(s3, "Цель, задачи и ожидаемый результат", logos)
    add_card(s3, 0.55, 1.45, 4.2, 5.8, "Цель", "Сформировать надежный контур считывания показаний манометра для интеграции в АРМ поверки")
    add_card(s3, 4.95, 1.45, 4.2, 5.8, "Задачи", "1) Оценить RANSAC и Hough\n2) Сравнить точность и скорость\n3) Выявить сложные кейсы\n4) Сформировать рекомендации")
    add_card(s3, 9.35, 1.45, 3.45, 5.8, "Результат этапа", "Датасет: 45 изображений\nМетрики: error/time\nВыбор базовой схемы для внедрения")

    # 4 в рамках чего
    s4 = prs.slides.add_slide(layout)
    setup_slide(s4, "Как этот этап встроен в общий проект", logos)
    add_bullets(
        s4,
        [
            "Этап 1: сбор и калибровка изображений по типам манометров",
            "Этап 2: сравнительное тестирование методов детекции окружности и центра",
            "Этап 3: выбор рабочего метода и интеграция в программный контур АРМ",
            "Этап 4: проверка на реальной установке и отладка пограничных случаев",
        ],
        0.85,
        1.6,
        7.0,
        4.7,
    )
    if len(archive_images) >= 6:
        s4.shapes.add_picture(str(archive_images[3]), Inches(7.8), Inches(1.6), width=Inches(5.0), height=Inches(2.6))
        s4.shapes.add_picture(str(archive_images[4]), Inches(7.8), Inches(4.3), width=Inches(2.45), height=Inches(2.3))
        s4.shapes.add_picture(str(archive_images[5]), Inches(10.35), Inches(4.3), width=Inches(2.45), height=Inches(2.3))

    # 5 RANSAC принципы
    s5 = prs.slides.add_slide(layout)
    setup_slide(s5, "Метод 1: RANSAC (устойчивое оценивание окружности)", logos)
    add_method_slide(
        s5,
        "Принцип RANSAC",
        [
            "Алгоритм случайно выбирает минимальные наборы точек контура",
            "Для каждой гипотезы окружности считает число согласованных точек (inliers)",
            "Лучшая модель выбирается по максимуму inliers и минимальной ошибке",
            "Метод устойчив к выбросам, но зависит от числа итераций",
        ],
        [
            "1. Предобработка и выделение границ",
            "2. Генерация гипотез окружности",
            "3. Отбор лучшей окружности",
            "4. Расчет угла стрелки и преобразование в давление",
        ],
        ransac_examples[0] if ransac_examples else None,
    )

    # 6 Hough принципы
    s6 = prs.slides.add_slide(layout)
    setup_slide(s6, "Метод 2: Hough Circle Transform", logos)
    add_method_slide(
        s6,
        "Принцип Hough",
        [
            "Каждый пиксель границы голосует за параметры окружности (x, y, r)",
            "Пики в аккумуляторе соответствуют наиболее вероятным окружностям",
            "Подход работает быстро и предсказуемо при хорошей контрастности",
            "Чувствителен к настройкам радиуса и порогов Canny/accumulator",
        ],
        [
            "1. Фильтрация и Canny",
            "2. Голосование в пространстве параметров",
            "3. Выбор доминирующей окружности",
            "4. Вычисление угла стрелки и давления",
        ],
        hough_examples[0] if hough_examples else None,
    )

    # 7 прямое сравнение с картинками
    s7 = prs.slides.add_slide(layout)
    setup_slide(s7, "Визуальное сравнение методов на одном кадре", logos)
    add_card(s7, 0.55, 1.35, 6.2, 5.85, "RANSAC", "Выделение окружности и центра на результирующем кадре")
    add_card(s7, 6.85, 1.35, 6.0, 5.85, "Hough", "Аналогичный кадр после Hough Circle Transform")
    if ransac_examples:
        s7.shapes.add_picture(str(ransac_examples[1]), Inches(0.85), Inches(2.0), width=Inches(5.65), height=Inches(4.9))
    if hough_examples:
        s7.shapes.add_picture(str(hough_examples[1]), Inches(7.15), Inches(2.0), width=Inches(5.45), height=Inches(4.9))

    # 8 инфографика ошибки
    s8 = prs.slides.add_slide(layout)
    setup_slide(s8, "Инфографика: точность методов", logos)
    add_card(s8, 0.55, 1.35, 8.7, 5.85, "Метрики точности по analysis_results_1_ru.xlsx", "")
    s8.shapes.add_picture(str(charts["error"]), Inches(0.95), Inches(2.1), width=Inches(7.9), height=Inches(4.7))
    add_card(
        s8,
        9.45,
        1.35,
        3.4,
        5.85,
        "Ключевой вывод",
        f"Медиана ошибки:\nRANSAC {metrics['med_err_r']:.3f}\nHough {metrics['med_err_h']:.3f}\n\nПо точности методы близки,\nна чистых кадрах Hough не уступает.",
    )

    # 9 инфографика времени
    s9 = prs.slides.add_slide(layout)
    setup_slide(s9, "Инфографика: производительность", logos)
    add_card(s9, 0.55, 1.35, 6.7, 5.85, "Скорость обработки", "")
    s9.shapes.add_picture(str(charts["time"]), Inches(0.95), Inches(2.0), width=Inches(6.0), height=Inches(4.6))
    add_card(
        s9,
        7.45,
        1.35,
        5.4,
        5.85,
        "Итоги сравнения",
        f"Обработано кадров: {int(metrics['n'])}\nСреднее время:\nRANSAC {metrics['mean_time_r']:.1f} мс\nHough {metrics['mean_time_h']:.1f} мс\n\nHough быстрее в среднем,\nRANSAC полезен для верификации сложных кейсов.",
    )

    # 10 финал
    s10 = prs.slides.add_slide(layout)
    setup_slide(s10, "Выводы и следующие шаги", logos)
    add_bullets(
        s10,
        [
            "Базовая рекомендация: Hough как основной online-метод в АРМ",
            "RANSAC использовать как проверочный/резервный контур на сложных кадрах",
            "Расширить датасет и добавить автоматическую диагностику выбросов",
            "После этого этапа перейти к испытаниям на стенде СамГТУ",
        ],
        0.9,
        1.7,
        7.4,
        4.8,
    )
    fin = s10.shapes.add_shape(MSO_SHAPE.CHEVRON, Inches(8.1), Inches(2.0), Inches(4.7), Inches(3.8))
    fin.fill.solid()
    fin.fill.fore_color.rgb = ACCENT
    fin.line.fill.background()
    tf = fin.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    p.text = "Готово к обсуждению\nи корректировке под формат защиты"
    p.alignment = PP_ALIGN.CENTER
    p.font.name = "Arial"
    p.font.bold = True
    p.font.size = Pt(20)
    p.font.color.rgb = RGBColor(255, 255, 255)

    prs.save(OUT_PPTX)
    print(f"Saved: {OUT_PPTX}")


if __name__ == "__main__":
    make_presentation()

