"""
Batch calibration tool for all manometer folders in dataset.

For each folder (e.g. "Manom 1"):
  1) Open one image from this folder
  2) Click 3 points: center, scale minimum, scale maximum
  3) Press S to save calibration to <folder>/gauge_calib.json

Controls:
  Z / Ctrl+Z - undo last click
  S          - save calibration for current folder
  N          - skip current folder
  Q / ESC    - quit
"""

import os
import cv2
import math
import json
import numpy as np


# --- paths ---
DATASET_PATH = r"C:\Users\ARDOOR GAMING\Desktop\Проект CV\dataset"
CALIB_FILE_NAME = "gauge_calib.json"
IMG_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")

# --- display ---
MAX_DIM = 900
POINT_RADIUS = 3
LINE_THICK = 1


def imread_unicode(path):
    with open(path, "rb") as f:
        data = np.frombuffer(f.read(), dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def compute_angle(center, point):
    dx = point[0] - center[0]
    dy = point[1] - center[1]
    angle = math.degrees(math.atan2(dx, -dy))
    if angle < 0:
        angle += 360
    return angle


def resize_for_display(img, max_dim=MAX_DIM):
    h, w = img.shape[:2]
    scale = min(max_dim / h, max_dim / w, 1.0)
    if scale < 1.0:
        disp = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        return disp, scale
    return img.copy(), 1.0


def draw_state(base_img, points_disp, scale):
    vis = base_img.copy()
    colors = [(0, 255, 255), (0, 60, 255), (255, 140, 0)]  # center, min, max
    labels = ["C", "MIN", "MAX"]

    for i, (x, y) in enumerate(points_disp):
        cv2.drawMarker(vis, (x, y), colors[i], cv2.MARKER_CROSS, 14, LINE_THICK, cv2.LINE_AA)
        cv2.circle(vis, (x, y), POINT_RADIUS, colors[i], -1, cv2.LINE_AA)
        cv2.putText(
            vis,
            labels[i],
            (x + 6, y - 6),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            colors[i],
            1,
            cv2.LINE_AA,
        )

    if len(points_disp) >= 2:
        cv2.line(vis, points_disp[0], points_disp[1], (0, 200, 255), LINE_THICK, cv2.LINE_AA)
    if len(points_disp) == 3:
        cv2.line(vis, points_disp[0], points_disp[2], (255, 180, 0), LINE_THICK, cv2.LINE_AA)

        c = (points_disp[0][0] / scale, points_disp[0][1] / scale)
        p_min = (points_disp[1][0] / scale, points_disp[1][1] / scale)
        p_max = (points_disp[2][0] / scale, points_disp[2][1] / scale)
        a_min = compute_angle(c, p_min)
        a_max = compute_angle(c, p_max)
        cv2.putText(
            vis,
            f"min: {a_min:.1f} deg, max: {a_max:.1f} deg",
            (10, vis.shape[0] - 12),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (180, 255, 50),
            1,
            cv2.LINE_AA,
        )

    hints = [
        "Click: CENTER",
        "Click: SCALE MIN POINT",
        "Click: SCALE MAX POINT",
        "Press S to save / Z to undo",
    ]
    hint = hints[min(len(points_disp), 3)]
    cv2.putText(vis, hint, (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.putText(
        vis,
        "Z=undo  S=save  N=skip  Q=quit",
        (10, 42),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        (200, 200, 200),
        1,
        cv2.LINE_AA,
    )
    return vis


class CalibrationAnnotator:
    def __init__(self):
        self.points_disp = []
        self.scale = 1.0
        self.base_img = None
        self.win_name = "Calibrate Manometer"
        self.window_ready = False
        self._ensure_window()

    def _ensure_window(self):
        if self.window_ready:
            return
        cv2.namedWindow(self.win_name, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(self.win_name, self._on_mouse)
        self.window_ready = True

    def close_window(self):
        if not self.window_ready:
            return
        try:
            cv2.destroyWindow(self.win_name)
        except cv2.error:
            pass
        self.window_ready = False

    def _on_mouse(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and len(self.points_disp) < 3:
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
        self.base_img, self.scale = resize_for_display(img)
        self.points_disp = []
        self._refresh()
        return True

    def undo(self):
        if self.points_disp:
            self.points_disp.pop()
            self._refresh()

    def is_ready(self):
        return len(self.points_disp) == 3

    def get_points_real(self):
        if len(self.points_disp) < 3:
            return None
        center = (self.points_disp[0][0] / self.scale, self.points_disp[0][1] / self.scale)
        p_min = (self.points_disp[1][0] / self.scale, self.points_disp[1][1] / self.scale)
        p_max = (self.points_disp[2][0] / self.scale, self.points_disp[2][1] / self.scale)
        return center, p_min, p_max

    @staticmethod
    def _action_from_key(key):
        if key == -1:
            return None
        if key == 27:  # ESC
            return "quit"
        if key == 26:  # Ctrl+Z
            return "undo"
        if 0 <= key <= 0x10FFFF:
            ch = chr(key).lower()
            if ch in ("z", "я"):
                return "undo"
            if ch in ("s", "ы"):
                return "save"
            if ch in ("n", "т"):
                return "skip"
            if ch in ("q", "й"):
                return "quit"
        return None

    def run_loop(self):
        while True:
            key = cv2.waitKeyEx(20)
            action = self._action_from_key(key)

            if action == "undo":
                self.undo()
            elif action == "save":
                if self.is_ready():
                    return "save"
                print("  ⚠  Нужно поставить 3 точки перед сохранением.")
            elif action == "skip":
                return "skip"
            elif action == "quit":
                return "quit"

            if cv2.getWindowProperty(self.win_name, cv2.WND_PROP_VISIBLE) < 1:
                return "quit"


def collect_manometer_folders(dataset_path):
    folders = []
    if not os.path.isdir(dataset_path):
        return folders
    for name in sorted(os.listdir(dataset_path)):
        full = os.path.join(dataset_path, name)
        if os.path.isdir(full) and name.lower().startswith("manom"):
            folders.append((name, full))
    return folders


def collect_images(folder_path):
    images = []
    for name in sorted(os.listdir(folder_path)):
        full = os.path.join(folder_path, name)
        if not os.path.isfile(full):
            continue
        if os.path.splitext(name)[1].lower() in IMG_EXTS:
            images.append(full)
    return images


def pick_image_for_calibration(images):
    # Берём первое изображение по алфавиту, этого достаточно для калибровки типа.
    return images[0] if images else None


def ask_float(prompt, default=None):
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            return float(raw.replace(",", "."))
        except ValueError:
            print("  ⚠  Введите число.")


def ask_text(prompt, default=None):
    raw = input(prompt).strip()
    if raw:
        return raw
    return default if default is not None else ""


def load_existing_calib(calib_path):
    if not os.path.exists(calib_path):
        return None
    try:
        with open(calib_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_calib(calib_path, calib_data):
    with open(calib_path, "w", encoding="utf-8") as f:
        json.dump(calib_data, f, indent=4, ensure_ascii=False)


def main():
    print("=" * 68)
    print("  Batch Calibration Tool — Манометры")
    print("=" * 68)
    print(f"  Датасет: {DATASET_PATH}")
    print()
    print("  Управление в окне:")
    print("    ЛКМ         — ставить точки: центр -> min -> max")
    print("    Z           — отменить последнюю точку")
    print("    S           — сохранить калибровку текущего манометра")
    print("    N           — пропустить текущий манометр")
    print("    Q / ESC     — завершить")
    print("=" * 68)

    folders = collect_manometer_folders(DATASET_PATH)
    if not folders:
        print("❌ Не найдены папки манометров.")
        return

    annotator = CalibrationAnnotator()
    saved = 0
    skipped = 0

    for i, (manom_name, manom_path) in enumerate(folders, 1):
        images = collect_images(manom_path)
        if not images:
            print(f"\n[{i}/{len(folders)}] {manom_name}: нет изображений, пропуск.")
            skipped += 1
            continue

        calib_path = os.path.join(manom_path, CALIB_FILE_NAME)
        existing = load_existing_calib(calib_path)
        img_path = pick_image_for_calibration(images)
        img_name = os.path.basename(img_path)

        print(f"\n[{i}/{len(folders)}] {manom_name}")
        print(f"  Фото для калибровки: {img_name}")
        print(f"  JSON: {calib_path}")

        if existing:
            print(
                "  Текущая калибровка: "
                f"{existing.get('value_min', '?')}..{existing.get('value_max', '?')} "
                f"{existing.get('unit', 'MPa')}"
            )

        ok = annotator.load_image(img_path)
        if not ok:
            print("  ⚠  Не удалось открыть изображение, пропуск.")
            skipped += 1
            continue

        action = annotator.run_loop()
        if action == "quit":
            print("\nВыход по запросу пользователя.")
            break
        if action == "skip":
            print("  → Пропущено.")
            skipped += 1
            continue

        points = annotator.get_points_real()
        if points is None:
            print("  ⚠  Недостаточно точек, пропуск.")
            skipped += 1
            continue

        center, p_min, p_max = points
        angle_min = compute_angle(center, p_min)
        angle_max = compute_angle(center, p_max)

        radius_min = math.hypot(p_min[0] - center[0], p_min[1] - center[1])
        radius_max = math.hypot(p_max[0] - center[0], p_max[1] - center[1])
        radius = int(round((radius_min + radius_max) / 2.0))

        print(f"  angle_min={angle_min:.2f}°, angle_max={angle_max:.2f}°, radius={radius}")

        # Ввод значений шкалы делаем только в консоли.
        annotator.close_window()

        default_min = existing.get("value_min") if existing else 0.0
        default_max = existing.get("value_max") if existing else 1.0
        default_unit = existing.get("unit") if existing else "MPa"

        value_min = ask_float(f"  value_min (Enter={default_min}): ", default=default_min)
        value_max = ask_float(f"  value_max (Enter={default_max}): ", default=default_max)
        unit = ask_text(f"  unit (Enter={default_unit}): ", default=default_unit)

        calib_data = {
            "radius": radius,
            "angle_min": angle_min,
            "angle_max": angle_max,
            "value_min": value_min,
            "value_max": value_max,
            "unit": unit,
        }
        save_calib(calib_path, calib_data)
        print("  ✓ Калибровка сохранена.")
        saved += 1

    cv2.destroyAllWindows()
    print("\n" + "=" * 68)
    print(f"Готово. Сохранено: {saved}, пропущено: {skipped}")


if __name__ == "__main__":
    main()

