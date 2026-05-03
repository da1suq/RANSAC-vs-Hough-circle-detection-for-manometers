import cv2
import numpy as np
import math
import json
 
 
# ==========================
# УГОЛ (из barometer_reader.py)
# Считает угол от вертикали вниз по часовой стрелке (0° = вниз)
# Это физически правильно для манометров: шкала 0 обычно снизу
# В отличие от твоего варианта, где 0° = вправо (стандартный arctan2)
# ==========================
 
def compute_angle(center, point):
    dx = point[0] - center[0]
    dy = point[1] - center[1]
    angle = math.degrees(math.atan2(dx, -dy))
    if angle < 0:
        angle += 360
    return angle
 
 
# ==========================
# ПЕРЕВОД УГЛА В ЗНАЧЕНИЕ (из barometer_reader.py)
# Требует calib_data — словарь с полями:
#   angle_min, angle_max  — углы начала и конца шкалы (в градусах, система compute_angle)
#   value_min, value_max  — физические значения (напр. 0 и 1.5 МПа)
# Возвращает None если угол вне диапазона шкалы
# ==========================
 
def angle_to_value(angle, calib_data):
    a_min = calib_data['angle_min']
    a_max = calib_data['angle_max']
    v_min = calib_data['value_min']
    v_max = calib_data['value_max']
 
    if a_max < a_min:
        # шкала переходит через 360° (напр. 300° → 60°)
        if angle < a_min:
            angle += 360
        if angle < a_min or angle > a_max + 360:
            return None
        value = v_min + (angle - a_min) * (v_max - v_min) / (a_max + 360 - a_min)
    else:
        if angle < a_min or angle > a_max:
            return None
        value = v_min + (angle - a_min) * (v_max - v_min) / (a_max - a_min)
 
    return round(value, 3)
 
 
# ==========================
# КАЛИБРОВКА (из barometer_reader.py)
# Пользователь кликает 3 точки на изображении:
#   1. Центр циферблата
#   2. Точка шкалы = минимальное значение (напр. 0)
#   3. Точка шкалы = максимальное значение (напр. 1.5)
# Сохраняет калибровку в JSON-файл
# ==========================
 
def calibrate_gauge(image_path, output_calib_file='gauge_calib.json'):
    img = cv2.imread(image_path)
    if img is None:
        print("Ошибка загрузки изображения")
        return None
 
    clone = img.copy()
    cv2.namedWindow('Calibration')
    cv2.imshow('Calibration', clone)
    points = []
 
    def mouse_callback(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            points.append((x, y))
            cv2.circle(clone, (x, y), 5, (0, 0, 255), -1)
            cv2.putText(clone, str(len(points)), (x + 8, y - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 0), 1)
            cv2.imshow('Calibration', clone)
 
    cv2.setMouseCallback('Calibration', mouse_callback)
 
    print("Инструкция:")
    print("  1. Клик — центр циферблата")
    print("  2. Клик — точка минимума на шкале (напр. 0)")
    print("  3. Клик — точка максимума на шкале (напр. 1.5)")
    print("После трёх кликов нажмите ESC")
 
    while True:
        key = cv2.waitKey(1) & 0xFF
        if key == 27 and len(points) >= 3:
            break
        elif key == 27:
            print("Нужно выбрать минимум 3 точки")
 
    cv2.destroyAllWindows()
 
    if len(points) < 3:
        print("Калибровка отменена")
        return None
 
    center = points[0]
    p_min  = points[1]
    p_max  = points[2]
 
    angle_min = compute_angle(center, p_min)
    angle_max = compute_angle(center, p_max)
    radius    = int(math.hypot(p_max[0] - center[0], p_max[1] - center[1]))
 
    print(f"Угол минимума: {angle_min:.1f}°")
    print(f"Угол максимума: {angle_max:.1f}°")
    print(f"Радиус: {radius} пикс.")
 
    if angle_min > angle_max:
        print("Угол минимума > угла максимума (шкала против часовой или клики в обратном порядке)")
        resp = input("Поменять min и max местами? (y/n): ").strip().lower()
        if resp == 'y':
            angle_min, angle_max = angle_max, angle_min
 
    min_val = float(input("Минимальное значение на шкале (напр. 0): "))
    max_val = float(input("Максимальное значение на шкале (напр. 1.5): "))
 
    calib_data = {
        'radius':    radius,
        'angle_min': angle_min,
        'angle_max': angle_max,
        'value_min': min_val,
        'value_max': max_val,
        'unit':      'MPa'
    }
 
    with open(output_calib_file, 'w') as f:
        json.dump(calib_data, f, indent=4)
 
    print(f"Калибровка сохранена в {output_calib_file}")
    return calib_data
 
 
def load_calibration(calib_file):
    with open(calib_file, 'r') as f:
        return json.load(f)
 
 
# ==========================
# УМНЫЙ ВЫБОР ЛИНИИ-СТРЕЛКИ (из barometer_reader.py)
# Критерий: один конец линии близко к центру, другой — далеко
# Это умнее чем "самая длинная линия" — реже ошибается
# lines — результат HoughLinesP
# center — (cx, cy) как tuple
# radius — радиус циферблата
# ==========================
 
def find_best_needle_line(lines, center, radius):
    close_thresh = radius * 0.15
    far_thresh   = radius * 0.40
 
    best_line  = None
    best_score = float('inf')
 
    for line in lines:
        x1, y1, x2, y2 = line[0]
        d1 = math.hypot(x1 - center[0], y1 - center[1])
        d2 = math.hypot(x2 - center[0], y2 - center[1])
        close_dist = min(d1, d2)
        far_dist   = max(d1, d2)
 
        if close_dist < close_thresh and far_dist > far_thresh:
            score = close_dist - far_dist  # чем меньше — тем лучше
            if score < best_score:
                best_score = score
                best_line  = (x1, y1, x2, y2)
 
    # Если не нашли с жёсткими порогами — пробуем мягче
    if best_line is None:
        close_thresh = radius * 0.25
        far_thresh   = radius * 0.30
        for line in lines:
            x1, y1, x2, y2 = line[0]
            d1 = math.hypot(x1 - center[0], y1 - center[1])
            d2 = math.hypot(x2 - center[0], y2 - center[1])
            close_dist = min(d1, d2)
            far_dist   = max(d1, d2)
            if close_dist < close_thresh and far_dist > far_thresh:
                score = close_dist - far_dist
                if score < best_score:
                    best_score = score
                    best_line  = (x1, y1, x2, y2)
 
    if best_line is None:
        return None, None
 
    x1, y1, x2, y2 = best_line
    d1  = math.hypot(x1 - center[0], y1 - center[1])
    d2  = math.hypot(x2 - center[0], y2 - center[1])
    tip = (x1, y1) if d1 > d2 else (x2, y2)
 
    return best_line, tip
 
 
# ==========================
# МЕТОД ХАФА ДЛЯ ОКРУЖНОСТИ (из файла 1 + barometer_reader.py)
# Параметры подобраны под датасет манометров (из hough_config.py)
# Возвращает (center, radius) или (None, None)
# ==========================
 
DEFAULT_HOUGH_PARAMS = {
    'canny1':         158,
    'canny2':         200,
    'hough_thresh':    90,
    'min_line_len':    90,
    'max_line_gap':    15,
    'circle_param1':  100,
    'circle_param2':   56,
    'min_radius':     135,
    'max_radius':     290,
}
 
def hough_circle_detection(gray_blurred, params=None):
    if params is None:
        params = DEFAULT_HOUGH_PARAMS
 
    circles = cv2.HoughCircles(
        gray_blurred,
        cv2.HOUGH_GRADIENT,
        dp=1,
        minDist=50,
        param1=params['circle_param1'],
        param2=params['circle_param2'],
        minRadius=params['min_radius'],
        maxRadius=params['max_radius']
    )
 
    if circles is None:
        return None, None
 
    circles = np.uint16(np.around(circles))
    best = circles[0, 0]  # берём первую (наиболее уверенную) окружность
    center = np.array([float(best[0]), float(best[1])])
    radius = float(best[2])
 
    return center, radius
 
 
# ==========================
# ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ
# Рисует опорную ось (0° вниз) для визуализации
# ==========================
 
def draw_reference_axis(frame, center, radius, color=(0, 255, 255), thickness=1):
    down_point = (center[0], center[1] + int(radius))
    cv2.line(frame, center, down_point, color, thickness)
    cv2.putText(frame, "0deg", (down_point[0] - 20, down_point[1] - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
 