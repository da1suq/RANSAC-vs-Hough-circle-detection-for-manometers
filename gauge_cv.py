"""
gauge_cv.py — библиотека компьютерного зрения для считывания аналоговых манометров.

Структура:
    1. Preprocessing       — чтение изображения, предобработка, детекция контуров
    2. Circle detection    — два метода: RANSAC (твой) и Hough Circle (коллеги)
    3. Needle detection    — поиск стрелки и вычисление угла
    4. Calibration         — калибровка шкалы и перевод угла в значение (МПа)
    5. Visualization       — отрисовка результата
    6. Pipeline            — process_image(), склеивает всё вместе
"""

import cv2
import numpy as np
import math
import json
import time

# =============================================================================
# C++ RANSAC — опциональный модуль (pybind11)
# Если .pyd не собран — автоматически используется Python fallback
# =============================================================================

_CPP_AVAILABLE: bool = False
_ransac_cpp = None

try:
    import ransac_circle_cpp as _ransac_cpp  # type: ignore
    _CPP_AVAILABLE = True
    print("✅ C++ RANSAC loaded")
except ImportError as e:
    print(f"⚠️ C++ RANSAC NOT loaded: {e}")
    print("   Используется Python fallback (медленнее)")


# =============================================================================
# 1. PREPROCESSING
# =============================================================================

def imread_unicode(path):
    """
    Читает изображение с поддержкой кириллических путей.
    cv2.imread() не работает с путями на кириллице на Windows —
    обходим это через чтение файла как байтов.
    """
    with open(path, "rb") as f:
        data = np.frombuffer(f.read(), dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def preprocess(img):
    """
    Предобрабатывает изображение для детекции контуров.

    Возвращает:
        (gray, edges, pts) или None если контуры не найдены
        gray  — grayscale с блюром (для HoughCircles)
        edges — карта рёбер Canny
        pts   — массив точек всех контуров (для RANSAC)
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 1.2)

    edges = cv2.Canny(gray, 60, 180)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if len(contours) == 0:
        return None

    pts = np.vstack(contours).squeeze()

    # squeeze() может вернуть 1D массив если контур всего один
    if pts.ndim == 1:
        pts = pts.reshape(1, 2)

    return gray, edges, pts


# =============================================================================
# 2. CIRCLE DETECTION
# =============================================================================

# --- Метод 1: RANSAC (твой) ---

def circle_from_3_pts(p1, p2, p3):
    """
    Вычисляет окружность по трём точкам.
    Возвращает (center, radius) или (None, None) если точки коллинеарны.
    """
    temp  = p2 - p1
    temp2 = p3 - p1
    det   = temp[0] * temp2[1] - temp[1] * temp2[0]

    if abs(det) < 1e-6:
        return None, None

    A = np.linalg.norm(p2 - p1) ** 2
    B = np.linalg.norm(p3 - p1) ** 2

    cx = p1[0] + (temp2[1] * A - temp[1] * B) / (2 * det)
    cy = p1[1] + (temp[0] * B - temp2[0] * A) / (2 * det)

    center = np.array([cx, cy])
    radius = np.linalg.norm(center - p1)

    return center, radius


def _ransac_python(pts, num_iters, tolerance, min_radius, max_radius):
    """Python fallback реализация RANSAC (используется если C++ не собран)."""
    best_inliers = 0
    best_center  = None
    best_radius  = None

    for _ in range(num_iters):
        idx = np.random.choice(len(pts), 3, replace=False)
        p1, p2, p3 = pts[idx]

        center, radius = circle_from_3_pts(p1, p2, p3)

        if center is None:
            continue
        if radius < min_radius or radius > max_radius:
            continue

        dists   = np.abs(np.linalg.norm(pts - center, axis=1) - radius)
        inliers = np.sum(dists < tolerance)

        if inliers > best_inliers:
            best_inliers = inliers
            best_center  = center
            best_radius  = radius

    return best_center, best_radius


def ransac_circle(pts, num_iters=2000, tolerance=3,
                  min_radius=135, max_radius=280):
    """
    Детектирует окружность методом RANSAC.

    Если собран C++ модуль (ransac_circle_cpp) — использует его.
    Иначе — Python fallback.

    Параметры:
        pts        — массив точек контуров (N, 2)
        num_iters  — число итераций RANSAC
        tolerance  — допуск в пикселях
        min_radius, max_radius — ограничения на радиус

    Возвращает:
        (center, radius) или (None, None)
    """
    pts_f = pts.astype(np.float64)

    if _CPP_AVAILABLE:
        cx, cy, r = _ransac_cpp.ransac_circle(pts_f, num_iters, float(tolerance),
                                      float(min_radius), float(max_radius))
        if r < 0:
            return None, None
        return np.array([cx, cy]), r
    else:
        return _ransac_python(pts_f, num_iters, float(tolerance),
                              float(min_radius), float(max_radius))


# --- Метод 2: Hough Circle Transform (коллеги) ---

HOUGH_PARAMS = {
    'circle_param1': 100,
    'circle_param2':  56,
    'min_radius':    135,
    'max_radius':    290,
}


def hough_circle(gray_blurred, params=None):
    """
    Детектирует окружность методом Hough Circle Transform (cv2.HoughCircles).

    Параметры:
        gray_blurred — grayscale изображение после GaussianBlur
        params       — словарь с параметрами (по умолчанию HOUGH_PARAMS)

    Возвращает:
        (center, radius) или (None, None)
    """
    if params is None:
        params = HOUGH_PARAMS

    # Несколько попыток по param2: если базовый порог слишком строгий,
    # постепенно ослабляем его для трудных кадров.
    p2_base = params['circle_param2']
    p2_try = [p2_base, max(20, int(p2_base * 0.9)), max(18, int(p2_base * 0.8)), 36, 30]
    circles = None
    for p2 in p2_try:
        circles = cv2.HoughCircles(
            gray_blurred,
            cv2.HOUGH_GRADIENT,
            dp=1,
            minDist=50,
            param1=params['circle_param1'],
            param2=p2,
            minRadius=params['min_radius'],
            maxRadius=params['max_radius']
        )
        if circles is not None:
            break

    if circles is None:
        return None, None

    circles = np.uint16(np.around(circles))
    best    = circles[0, 0]  # первая — наиболее уверенная

    center = np.array([float(best[0]), float(best[1])])
    radius = float(best[2])

    return center, radius


# =============================================================================
# 3. NEEDLE DETECTION
# =============================================================================

def compute_angle(center, point):
    """
    Вычисляет угол от центра до точки.

    Система координат: 0° = вниз, по часовой стрелке.
    Физически правильно для манометров — шкала 0 обычно внизу слева.
    """
    dx = point[0] - center[0]
    dy = point[1] - center[1]
    angle = math.degrees(math.atan2(dx, -dy))
    if angle < 0:
        angle += 360
    return angle


def _mask_inside_circle(edges, center, radius):
    """
    Возвращает маску рёбер только внутри окружности (95% радиуса).
    Отсекает рёбра циферблата, оставляет стрелку.
    """
    mask = np.zeros_like(edges)
    ys, xs = np.nonzero(edges)
    for x, y in zip(xs, ys):
        if np.linalg.norm(np.array([x, y]) - center) < radius * 0.95:
            mask[y, x] = 255
    return mask


def _ray_support(mask, center, tip, samples=28):
    """Доля edge-пикселей на луче центр->tip."""
    h, w = mask.shape[:2]
    cx, cy = float(center[0]), float(center[1])
    tx, ty = float(tip[0]), float(tip[1])
    hits = 0
    total = 0
    for i in range(1, samples + 1):
        t = i / samples
        x = int(round(cx + (tx - cx) * t))
        y = int(round(cy + (ty - cy) * t))
        if 0 <= x < w and 0 <= y < h:
            total += 1
            if mask[y, x] > 0:
                hits += 1
    if total == 0:
        return 0.0
    return hits / total


def find_needle_angle(edges, center, radius, calib_data=None):
    """
    Находит стрелку манометра и возвращает угол её направления.

    Алгоритм (три уровня fallback):
        1. Строгий критерий: один конец близко к центру, другой далеко
        2. Мягкий критерий: расширенные пороги
        3. Самая длинная линия

    Возвращает:
        (angle, line, tip) или (None, None, None)
    """
    mask = _mask_inside_circle(edges, center, radius)

    lines = cv2.HoughLinesP(
        mask,
        rho=1,
        theta=np.pi / 180,
        threshold=50,
        minLineLength=50,
        maxLineGap=10
    )

    if lines is None:
        return None, None, None

    cx, cy = center[0], center[1]
    candidates = []

    for line in lines:
        x1, y1, x2, y2 = line[0]
        d1 = math.hypot(x1 - cx, y1 - cy)
        d2 = math.hypot(x2 - cx, y2 - cy)
        close_dist = min(d1, d2)
        far_dist = max(d1, d2)
        length = math.hypot(x2 - x1, y2 - y1)
        tip = (x1, y1) if d1 > d2 else (x2, y2)
        angle = compute_angle(center, tip)

        # Узкий фикс для неоднозначных линий:
        # если концы почти равноудалены, а калибровка говорит, что в шкале
        # только один из концов — выбираем его как tip.
        in_scale = False
        if calib_data is not None:
            if abs(d1 - d2) < radius * 0.12:
                a1 = compute_angle(center, (x1, y1))
                a2 = compute_angle(center, (x2, y2))
                in1 = angle_to_value(a1, calib_data, clamp_out_of_range=False) is not None
                in2 = angle_to_value(a2, calib_data, clamp_out_of_range=False) is not None
                if in1 != in2:
                    tip = (x1, y1) if in1 else (x2, y2)
                    angle = a1 if in1 else a2
                elif in1 and in2:
                    # Оба конца "легальны" по шкале: выбираем тот, у кого
                    # больше поддержка edge-пикселями по лучу от центра.
                    s1 = _ray_support(mask, center, (x1, y1))
                    s2 = _ray_support(mask, center, (x2, y2))
                    if abs(s1 - s2) > 0.05:
                        tip = (x1, y1) if s1 > s2 else (x2, y2)
                        angle = a1 if s1 > s2 else a2
            in_scale = angle_to_value(angle, calib_data, clamp_out_of_range=False) is not None

        candidates.append({
            'line': (x1, y1, x2, y2),
            'close': close_dist,
            'far': far_dist,
            'length': length,
            'tip': tip,
            'angle': angle,
            'in_scale': in_scale,
        })

    # Если есть калибровка, сначала выбираем линию, у которой tip попадает в шкалу.
    if calib_data is not None:
        in_scale_candidates = [c for c in candidates if c['in_scale'] and c['far'] > radius * 0.25]
        if in_scale_candidates:
            best = min(in_scale_candidates, key=lambda c: (c['close'] - c['far'], -c['length']))
            return best['angle'], best['line'], best['tip']

    close_thresh = radius * 0.15
    far_thresh   = radius * 0.40
    best_line    = None
    best_score   = float('inf')

    for c in candidates:
        if c['close'] < close_thresh and c['far'] > far_thresh:
            score = c['close'] - c['far']
            if score < best_score:
                best_score = score
                best_line = c['line']

    # Fallback 1: мягкие пороги
    if best_line is None:
        close_thresh = radius * 0.25
        far_thresh   = radius * 0.30
        for c in candidates:
            if c['close'] < close_thresh and c['far'] > far_thresh:
                score = c['close'] - c['far']
                if score < best_score:
                    best_score = score
                    best_line = c['line']

    # Fallback 2: самая длинная линия
    if best_line is None:
        max_len = 0
        source = candidates
        if calib_data is not None:
            # Если возможно, среди fallback берём самую длинную линию в пределах шкалы.
            in_scale = [c for c in candidates if c['in_scale']]
            if in_scale:
                source = in_scale
        for c in source:
            if c['length'] > max_len:
                max_len = c['length']
                best_line = c['line']

    if best_line is None:
        return None, None, None

    x1, y1, x2, y2 = best_line
    d1  = math.hypot(x1 - cx, y1 - cy)
    d2  = math.hypot(x2 - cx, y2 - cy)
    tip = (x1, y1) if d1 > d2 else (x2, y2)

    angle = compute_angle(center, tip)

    return angle, best_line, tip


# =============================================================================
# 4. CALIBRATION
# =============================================================================

def calibrate_gauge(image_path, output_file='gauge_calib.json'):
    """
    Интерактивная калибровка манометра.
    Кликните: 1) центр, 2) минимум шкалы, 3) максимум шкалы, затем ESC.
    """
    img = imread_unicode(image_path)
    if img is None:
        print("Ошибка: не удалось загрузить изображение")
        return None

    MAX_DIM = 800
    h, w = img.shape[:2]
    scale = min(MAX_DIM / w, MAX_DIM / h, 1.0)
    if scale < 1.0:
        display = cv2.resize(img, (int(w * scale), int(h * scale)))
    else:
        display = img.copy()
        scale = 1.0

    clone          = display.copy()
    points_display = []
    points_orig    = []

    cv2.namedWindow('Calibration', cv2.WINDOW_AUTOSIZE)
    cv2.imshow('Calibration', clone)

    def mouse_callback(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            points_display.append((x, y))
            ox = int(x / scale)
            oy = int(y / scale)
            points_orig.append((ox, oy))

            cv2.circle(clone, (x, y), 5, (0, 0, 255), -1)
            labels = ['center', 'min', 'max']
            label  = labels[len(points_display) - 1] if len(points_display) <= 3 else str(len(points_display))
            cv2.putText(clone, label, (x + 8, y - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 0), 1)
            cv2.imshow('Calibration', clone)

    cv2.setMouseCallback('Calibration', mouse_callback)

    print("\nКалибровка манометра:")
    print("  1. Кликните центр циферблата")
    print("  2. Кликните точку минимума на шкале")
    print("  3. Кликните точку максимума на шкале")
    print("  Затем нажмите ESC\n")

    while True:
        key = cv2.waitKey(1) & 0xFF
        if key == 27:
            if len(points_orig) >= 3:
                break
            else:
                print(f"  Нужно 3 точки, отмечено: {len(points_orig)}")

    cv2.destroyAllWindows()

    if len(points_orig) < 3:
        print("Калибровка отменена")
        return None

    center_pt = points_orig[0]
    p_min     = points_orig[1]
    p_max     = points_orig[2]

    angle_min = compute_angle(center_pt, p_min)
    angle_max = compute_angle(center_pt, p_max)
    radius    = int(math.hypot(p_max[0] - center_pt[0], p_max[1] - center_pt[1]))

    print(f"  Угол минимума: {angle_min:.1f}°")
    print(f"  Угол максимума: {angle_max:.1f}°")
    print(f"  Радиус: {radius} пикс.")

    if angle_min > angle_max:
        print("  Угол минимума > максимума — возможно клики в обратном порядке")
        resp = input("  Поменять min и max местами? (y/n): ").strip().lower()
        if resp == 'y':
            angle_min, angle_max = angle_max, angle_min

    min_val = float(input("  Минимальное значение шкалы (напр. 0): "))
    max_val = float(input("  Максимальное значение шкалы (напр. 1.5): "))
    unit    = input("  Единица измерения (напр. MPa): ").strip() or "MPa"

    calib_data = {
        'radius':    radius,
        'angle_min': angle_min,
        'angle_max': angle_max,
        'value_min': min_val,
        'value_max': max_val,
        'unit':      unit,
    }

    with open(output_file, 'w') as f:
        json.dump(calib_data, f, indent=4)

    print(f"  Калибровка сохранена в {output_file}")
    return calib_data


def load_calibration(calib_file):
    """Загружает калибровку из JSON-файла."""
    with open(calib_file, 'r') as f:
        return json.load(f)


def angle_to_value(angle, calib_data, clamp_out_of_range=True):
    """
    Переводит угол стрелки в физическое значение по шкале.

    Шкала задаётся направлением от angle_min к angle_max в нашей системе углов.
    Если clamp_out_of_range=True, угол вне шкалы "прижимается" к ближайшей
    границе шкалы, и функция всегда возвращает числовое значение.
    Если clamp_out_of_range=False, при угле вне шкалы вернёт None.
    """
    a_min = calib_data['angle_min']
    a_max = calib_data['angle_max']
    v_min = calib_data['value_min']
    v_max = calib_data['value_max']

    sweep = (a_max - a_min) % 360.0
    if sweep == 0:
        # Деградированный случай (min и max совпали): возвращаем минимум шкалы.
        return round(v_min, 3)

    delta = (angle - a_min) % 360.0
    in_range = delta <= sweep

    if not in_range:
        if not clamp_out_of_range:
            return None
        # Прижимаем угол к ближайшему краю сегмента шкалы.
        if (delta - sweep) <= (360.0 - delta):
            delta = sweep
        else:
            delta = 0.0

    value = v_min + (delta / sweep) * (v_max - v_min)

    return round(value, 3)


# =============================================================================
# 5. VISUALIZATION
# =============================================================================

def draw_result(img, center, radius, line, tip, angle, value=None, unit='MPa'):
    """
    Рисует результат на изображении:
        — зелёный круг: найденная окружность
        — синяя линия: найденная стрелка
        — красная точка: остриё стрелки
        — текст: угол и значение
    """
    out = img.copy()
    cx, cy = int(center[0]), int(center[1])

    cv2.circle(out, (cx, cy), int(radius), (0, 255, 0), 2)
    cv2.circle(out, (cx, cy), 4, (0, 255, 0), -1)

    if line is not None:
        x1, y1, x2, y2 = line
        cv2.line(out, (x1, y1), (x2, y2), (255, 0, 0), 2)

    if tip is not None:
        cv2.circle(out, tip, 6, (0, 0, 255), -1)

    label = f"{angle:.1f} deg"
    if value is not None:
        label += f"  |  {value} {unit}"

    cv2.putText(out, label, (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)

    return out


def draw_reference_axis(img, center, radius):
    """Рисует опорную ось (0° = вниз) для визуализации системы координат."""
    out = img.copy()
    cx, cy = int(center[0]), int(center[1])
    down_pt = (cx, cy + int(radius))
    cv2.line(out, (cx, cy), down_pt, (0, 255, 255), 1)
    cv2.putText(out, "0deg", (down_pt[0] - 25, down_pt[1] - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
    return out


# =============================================================================
# 6. PIPELINE
# =============================================================================

def process_image(path, method='ransac', calib_data=None,
                  ransac_iters=2000, hough_params=None):
    """
    Полный pipeline обработки одного изображения манометра.

    Параметры:
        path         — путь к изображению
        method       — 'ransac' или 'hough'
        calib_data   — словарь калибровки (None — перевод в значение не выполняется)
        ransac_iters — число итераций RANSAC
        hough_params — параметры HoughCircles (для method='hough')

    Возвращает dict:
        {
            'img_draw': изображение с отрисовкой,
            'angle':    угол стрелки (float),
            'value':    физическое значение или None,
            'center':   np.array([cx, cy]),
            'radius':   float,
            'time_ms':  время детекции окружности в мс,
        }
        или None если обработка не удалась
    """
    img = imread_unicode(path)
    if img is None:
        print(f"Ошибка чтения: {path}")
        return None

    prep = preprocess(img)
    if prep is None:
        print(f"Контуры не найдены: {path}")
        return None

    gray, edges, pts = prep

    # --- детекция окружности (замеряем время для сравнения методов) ---
    t0 = time.perf_counter()

    if method == 'ransac':
        center, radius = ransac_circle(pts, num_iters=ransac_iters)
    elif method == 'hough':
        center, radius = hough_circle(gray, params=hough_params)
    else:
        print(f"Неизвестный метод: {method}. Используйте 'ransac' или 'hough'")
        return None

    t1 = time.perf_counter()
    elapsed_ms = (t1 - t0) * 1000

    if center is None:
        print(f"Окружность не найдена ({method}): {path}")
        return None

    # --- детекция стрелки ---
    angle, line, tip = find_needle_angle(edges, center, radius, calib_data=calib_data)

    if angle is None:
        print(f"Стрелка не найдена: {path}")
        return None

    # --- перевод в значение ---
    value = None
    if calib_data is not None:
        value = angle_to_value(angle, calib_data)

    # --- визуализация ---
    unit     = calib_data['unit'] if calib_data else 'MPa'
    img_draw = draw_result(img, center, radius, line, tip, angle, value, unit)

    return {
        'img_draw': img_draw,
        'angle':    angle,
        'value':    value,
        'center':   center,
        'radius':   radius,
        'time_ms':  elapsed_ms,
    }