"""
Ground Truth Annotation Tool for Manometer Dataset
====================================================
Для каждого изображения:
  1. Клик 1 — центр циферблата
  2. Клик 2 — конец стрелки (кончик)
  3. Ввод значения давления (MPa) в консоли
Угол считается автоматически (0° = вниз, по часовой стрелке).

Управление:
  Z / Ctrl+Z  — отменить последний клик (до 2 кликов назад)
  S           — сохранить и перейти к следующему фото
  Q / ESC     — выйти и сохранить прогресс
  SKIP        — пропустить текущее фото (не сохранять строку)
"""

import cv2
import numpy as np
import math
import os
import glob
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from datetime import datetime

# ── Настройки ──────────────────────────────────────────────────────────────
DATASET_PATH = r"C:\Users\ARDOOR GAMING\Desktop\Проект CV\dataset"
OUTPUT_XLSX  = r"C:\Users\ARDOOR GAMING\Desktop\Проект CV\ground_truth.xlsx"

MAX_DIM      = 900          # макс. сторона окна предпросмотра
POINT_RADIUS = 3            # маленькая точка (пиксели)
LINE_THICK   = 1
# ───────────────────────────────────────────────────────────────────────────

IMG_EXTS = ('.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif')

def imread_unicode(path):
    with open(path, "rb") as f:
        data = np.frombuffer(f.read(), dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)

def compute_angle(center, tip):
    dx = tip[0] - center[0]
    dy = tip[1] - center[1]
    angle = math.degrees(math.atan2(dx, -dy))
    if angle < 0:
        angle += 360
    return round(angle, 2)

def resize_for_display(img, max_dim=MAX_DIM):
    h, w = img.shape[:2]
    scale = min(max_dim / h, max_dim / w, 1.0)
    if scale < 1.0:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return img, scale

def draw_state(base_img, points_disp, scale):
    """Рисует текущее состояние (точки и линию) поверх base_img."""
    vis = base_img.copy()
    colors = [(0, 255, 255), (0, 80, 255)]   # центр=жёлтый, кончик=оранжевый
    labels = ["C", "T"]

    for i, pt in enumerate(points_disp):
        # крестик + маленькая окружность для точности
        x, y = pt
        cv2.drawMarker(vis, (x, y), colors[i], cv2.MARKER_CROSS, 14, LINE_THICK, cv2.LINE_AA)
        cv2.circle(vis, (x, y), POINT_RADIUS, colors[i], -1, cv2.LINE_AA)
        cv2.putText(vis, labels[i], (x + 6, y - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, colors[i], 1, cv2.LINE_AA)

    if len(points_disp) == 2:
        cv2.line(vis, points_disp[0], points_disp[1], (180, 255, 50), LINE_THICK, cv2.LINE_AA)
        # угол уже в реальных координатах
        c_real = (points_disp[0][0] / scale, points_disp[0][1] / scale)
        t_real = (points_disp[1][0] / scale, points_disp[1][1] / scale)
        angle = compute_angle(c_real, t_real)
        cv2.putText(vis, f"angle: {angle:.1f} deg",
                    (10, vis.shape[0] - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 255, 50), 1, cv2.LINE_AA)

    # подсказки
    step = len(points_disp)
    hints = ["Click: CENTER", "Click: NEEDLE TIP", "Press S to save / Z to undo"]
    hint  = hints[min(step, 2)]
    cv2.putText(vis, hint, (10, 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.putText(vis, "Z=undo  S=save  Q=quit",
                (10, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1, cv2.LINE_AA)
    return vis

class Annotator:
    def __init__(self):
        self.points_disp = []   # координаты на дисплейном изображении
        self.scale = 1.0
        self.base_img = None
        self.win_name = "Annotate Ground Truth"
        self.window_ready = False
        self._ensure_window()

    def _ensure_window(self):
        if self.window_ready:
            return
        cv2.namedWindow(self.win_name, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(self.win_name, self._on_mouse)
        self.window_ready = True

    def _on_mouse(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            if len(self.points_disp) < 2:
                self.points_disp.append((x, y))
                self._refresh()

    def _refresh(self):
        self._ensure_window()
        vis = draw_state(self.base_img, self.points_disp, self.scale)
        cv2.imshow(self.win_name, vis)

    def load_image(self, path):
        self._ensure_window()
        img = imread_unicode(path)
        if img is None:
            return False
        disp, self.scale = resize_for_display(img)
        self.base_img = disp
        self.points_disp = []
        self._refresh()
        return True

    def undo(self):
        if self.points_disp:
            self.points_disp.pop()
            self._refresh()

    def get_result(self):
        """Возвращает (center_real, tip_real) в исходных координатах."""
        if len(self.points_disp) < 2:
            return None, None
        c = (self.points_disp[0][0] / self.scale, self.points_disp[0][1] / self.scale)
        t = (self.points_disp[1][0] / self.scale, self.points_disp[1][1] / self.scale)
        return c, t

    def is_ready(self):
        return len(self.points_disp) == 2

    def close_window(self):
        if not self.window_ready:
            return
        try:
            cv2.destroyWindow(self.win_name)
        except cv2.error:
            pass
        self.window_ready = False

    def _parse_action_from_key(self, key):
        """
        Преобразует keycode из waitKeyEx в действие.
        Поддерживает английскую и русскую раскладки.
        """
        if key == -1:
            return None

        if key == 27:  # ESC
            return 'quit'
        if key in (26,):  # Ctrl+Z
            return 'undo'

        if 0 <= key <= 0x10FFFF:
            ch = chr(key).lower()
            if ch in ('z', 'я'):
                return 'undo'
            if ch in ('s', 'ы'):
                return 'save'
            if ch in ('q', 'й'):
                return 'quit'
            if ch in ('n', 'т'):
                return 'skip'

        return None

    def run_loop(self):
        """
        Возвращает:
          'save'  — оба клика сделаны, пользователь нажал S
          'skip'  — пропустить изображение
          'quit'  — выйти из программы
        """
        while True:
            key = cv2.waitKeyEx(20)
            action = self._parse_action_from_key(key)

            if action == 'undo':
                self.undo()
            elif action == 'save':
                if self.is_ready():
                    return 'save'
                else:
                    print("  ⚠  Поставьте обе точки перед сохранением.")
            elif action == 'quit':
                return 'quit'
            elif action == 'skip':
                return 'skip'

            # Проверяем, не закрыто ли окно
            if cv2.getWindowProperty(self.win_name, cv2.WND_PROP_VISIBLE) < 1:
                return 'quit'


def collect_images(dataset_path):
    images = []
    for manom_dir in sorted(os.listdir(dataset_path)):
        full_dir = os.path.join(dataset_path, manom_dir)
        if not os.path.isdir(full_dir):
            continue
        for ext in IMG_EXTS:
            for f in sorted(glob.glob(os.path.join(full_dir, f"*{ext}"))):
                images.append((manom_dir, f))
            for f in sorted(glob.glob(os.path.join(full_dir, f"*{ext.upper()}"))):
                images.append((manom_dir, f))
    # убираем дубли, сохраняя порядок
    seen = set()
    result = []
    for item in images:
        if item[1] not in seen:
            seen.add(item[1])
            result.append(item)
    return result


def load_existing_xlsx(path):
    """Загружает уже размеченные пути из существующего файла, чтобы пропустить их."""
    done = set()
    if not os.path.exists(path):
        return done
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[2]:   # колонка C — полный путь
            done.add(str(row[2]))
    return done


def create_or_open_xlsx(path):
    if os.path.exists(path):
        wb = openpyxl.load_workbook(path)
        ws = wb.active
        return wb, ws

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ground Truth"

    headers = [
        "Манометр", "Файл", "Полный путь",
        "Центр X", "Центр Y", "Кончик X", "Кончик Y",
        "Угол (°)", "Значение (MPa)", "Дата разметки"
    ]
    ws.append(headers)

    # стиль шапки
    header_fill = PatternFill("solid", start_color="1F4E79")
    header_font = Font(bold=True, color="FFFFFF", name="Arial", size=10)
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin = Side(style="thin", color="AAAAAA")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    col_widths = [14, 28, 55, 9, 9, 9, 9, 11, 16, 18]
    for i, (h, w) in enumerate(zip(headers, col_widths), start=1):
        cell = ws.cell(row=1, column=i)
        cell.value = h
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align
        cell.border = border
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"
    wb.save(path)
    return wb, ws


def append_row(ws, manom, filename, full_path, center, tip, angle, value):
    data_font   = Font(name="Arial", size=10)
    data_align  = Alignment(horizontal="center", vertical="center")
    thin = Side(style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    row_data = [
        manom,
        filename,
        full_path,
        round(center[0], 1),
        round(center[1], 1),
        round(tip[0], 1),
        round(tip[1], 1),
        angle,
        value,
        datetime.now().strftime("%Y-%m-%d %H:%M")
    ]
    ws.append(row_data)
    row_idx = ws.max_row
    for col in range(1, 11):
        cell = ws.cell(row=row_idx, column=col)
        cell.font = data_font
        cell.alignment = data_align
        cell.border = border
        if col == 8:   # угол — выделяем
            cell.font = Font(name="Arial", size=10, bold=True, color="1F4E79")


def main():
    print("=" * 60)
    print("  Ground Truth Annotation Tool — Манометры")
    print("=" * 60)
    print(f"  Датасет : {DATASET_PATH}")
    print(f"  Выход   : {OUTPUT_XLSX}")
    print()
    print("  Управление:")
    print("    Клик ЛКМ  — поставить точку (1-я: центр, 2-я: кончик)")
    print("    Z         — отменить последнюю точку")
    print("    S         — сохранить и перейти к следующему")
    print("    N         — пропустить изображение")
    print("    Q / ESC   — сохранить прогресс и выйти")
    print("=" * 60)

    if not os.path.isdir(DATASET_PATH):
        print(f"❌ Папка датасета не найдена: {DATASET_PATH}")
        return

    images = collect_images(DATASET_PATH)
    if not images:
        print("❌ Изображения не найдены в датасете.")
        return

    print(f"  Найдено изображений: {len(images)}")

    done_paths = load_existing_xlsx(OUTPUT_XLSX)
    print(f"  Уже размечено: {len(done_paths)}")

    wb, ws = create_or_open_xlsx(OUTPUT_XLSX)
    annotator = Annotator()

    saved_count = 0
    for idx, (manom, img_path) in enumerate(images):
        if img_path in done_paths:
            continue

        filename = os.path.basename(img_path)
        print(f"\n[{idx+1}/{len(images)}] {manom} / {filename}")

        if not annotator.load_image(img_path):
            print("  ⚠  Не удалось загрузить, пропускаю.")
            continue

        action = annotator.run_loop()

        if action == 'quit':
            print("\n  Выход. Прогресс сохранён.")
            break
        elif action == 'skip':
            print("  → Пропущено.")
            continue
        elif action == 'save':
            center, tip = annotator.get_result()
            angle = compute_angle(center, tip)
            # Убираем окно перед input(), чтобы клавиатура не оставалась в фокусе OpenCV.
            annotator.close_window()

            # запрашиваем значение давления
            while True:
                try:
                    val_str = input(f"  Значение (MPa) для {filename}: ").strip()
                    value = float(val_str)
                    break
                except ValueError:
                    print("  ⚠  Введите число (например: 1.2)")

            append_row(ws, manom, filename, img_path, center, tip, angle, value)
            wb.save(OUTPUT_XLSX)
            done_paths.add(img_path)
            saved_count += 1
            print(f"  ✓ Угол={angle}°  Значение={value} MPa  → сохранено")

    cv2.destroyAllWindows()
    wb.save(OUTPUT_XLSX)
    print(f"\n{'='*60}")
    print(f"  Готово! Размечено в этой сессии: {saved_count}")
    print(f"  Файл: {OUTPUT_XLSX}")


if __name__ == "__main__":
    main()
