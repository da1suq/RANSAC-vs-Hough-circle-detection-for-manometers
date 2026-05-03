"""
main.py — консольный интерфейс системы считывания манометров.
 
Меню:
    1. Калибровка манометра
    2. Обработать одно изображение
    3. Сравнить методы на одном изображении
    4. Обработать папку (эксперимент)
    5. Выход
"""
 
import os
import cv2
import json
import csv
 
from gauge_cv import (
    process_image,
    calibrate_gauge,
    load_calibration,
)
 
 
# =============================================================================
# Вспомогательные функции
# =============================================================================
 
def ask_path(prompt, must_exist=True):
    """Запрашивает путь у пользователя, проверяет существование."""
    while True:
        path = input(prompt).strip().strip('"')
        if not must_exist:
            return path
        if os.path.exists(path):
            return path
        print(f"  Не найдено: {path}")
 
 
def ask_calib():
    """Спрашивает путь к файлу калибровки, возвращает calib_data или None."""
    use = input("  Использовать калибровку? (y/n): ").strip().lower()
    if use != 'y':
        return None
    calib_path = ask_path("  Путь к файлу калибровки (.json): ")
    try:
        calib = load_calibration(calib_path)
        print(f"  Калибровка загружена: {calib['value_min']}–{calib['value_max']} {calib['unit']}")
        return calib
    except Exception as e:
        print(f"  Ошибка загрузки калибровки: {e}")
        return None
 
 
def ask_method():
    """Спрашивает метод детекции окружности."""
    while True:
        m = input("  Метод детекции окружности [ransac/hough] (Enter = ransac): ").strip().lower()
        if m == '':
            return 'ransac'
        if m in ('ransac', 'hough'):
            return m
        print("  Введите 'ransac' или 'hough'")
 
 
def show_and_save(result, out_path="result.png"):
    """Показывает результат и сохраняет изображение."""
    img   = result['img_draw']
    angle = result['angle']
    value = result['value']
    ms    = result['time_ms']
 
    print(f"\n  Угол стрелки : {angle:.2f}°")
    if value is not None:
        calib_unit = "MPa"
        print(f"  Показание   : {value} MPa")
    print(f"  Время (круг): {ms:.1f} мс")
 
    cv2.imwrite(out_path, img)
    print(f"  Сохранено   : {out_path}")
 
    cv2.imshow("Result", img)
    print("  (нажмите любую клавишу чтобы закрыть)")
    cv2.waitKey(0)
    cv2.destroyAllWindows()
 
 
# =============================================================================
# Пункты меню
# =============================================================================
 
def menu_calibrate():
    print("\n--- Калибровка ---")
    image_path = ask_path("  Путь к изображению: ")
    out_file   = input("  Имя файла калибровки (Enter = gauge_calib.json): ").strip()
    if not out_file:
        out_file = "gauge_calib.json"
    calibrate_gauge(image_path, out_file)
 
 
def menu_single():
    print("\n--- Обработка одного изображения ---")
    image_path = ask_path("  Путь к изображению: ")
    method     = ask_method()
    calib      = ask_calib()
 
    print(f"\n  Обработка ({method})...")
    result = process_image(image_path, method=method, calib_data=calib)
 
    if result is None:
        print("  Обработка не удалась")
        return
 
    show_and_save(result)
 
 
def menu_compare():
    """
    Запускает оба метода на одном изображении и показывает их рядом.
    Удобно для визуальной проверки перед полным экспериментом.
    """
    print("\n--- Сравнение методов на одном изображении ---")
    image_path = ask_path("  Путь к изображению: ")
    calib      = ask_calib()
 
    print("\n  Запуск RANSAC...")
    r_ransac = process_image(image_path, method='ransac', calib_data=calib)
 
    print("  Запуск Hough...")
    r_hough  = process_image(image_path, method='hough',  calib_data=calib)
 
    print("\n  Результаты:")
    print(f"  {'Метод':<10} {'Угол':>8} {'Значение':>10} {'Время (мс)':>12}")
    print(f"  {'-'*44}")
 
    for name, res in [('RANSAC', r_ransac), ('Hough', r_hough)]:
        if res is None:
            print(f"  {name:<10} {'—':>8} {'—':>10} {'—':>12}")
        else:
            val_str = f"{res['value']}" if res['value'] is not None else "—"
            print(f"  {name:<10} {res['angle']:>7.2f}° {val_str:>10} {res['time_ms']:>11.1f}")
 
    # показываем оба результата рядом
    if r_ransac is not None and r_hough is not None:
        cv2.imshow("RANSAC", r_ransac['img_draw'])
        cv2.imshow("Hough",  r_hough['img_draw'])
        print("\n  (нажмите любую клавишу чтобы закрыть)")
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    elif r_ransac is not None:
        cv2.imshow("RANSAC", r_ransac['img_draw'])
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    elif r_hough is not None:
        cv2.imshow("Hough", r_hough['img_draw'])
        cv2.waitKey(0)
        cv2.destroyAllWindows()
 
 
def menu_experiment():
    """
    Обрабатывает всю папку с изображениями обоими методами.
    Сохраняет результаты в CSV для анализа.
 
    Структура CSV:
        filename, ransac_angle, ransac_time_ms, ransac_cx, ransac_cy, ransac_r,
                  hough_angle,  hough_time_ms,  hough_cx,  hough_cy,  hough_r
    """
    print("\n--- Эксперимент: обработка папки ---")
    folder   = ask_path("  Путь к папке с изображениями: ")
    calib    = ask_calib()
    out_csv  = input("  Имя CSV-файла (Enter = results.csv): ").strip()
    if not out_csv:
        out_csv = "results.csv"
 
    # собираем список изображений
    exts   = {'.png', '.jpg', '.jpeg', '.bmp'}
    images = sorted([
        f for f in os.listdir(folder)
        if os.path.splitext(f)[1].lower() in exts
    ])
 
    if not images:
        print("  Изображений не найдено")
        return
 
    print(f"\n  Найдено изображений: {len(images)}")
    print(f"  {'#':<4} {'Файл':<35} {'RANSAC°':>8} {'R.мс':>7} {'Hough°':>8} {'H.мс':>7}")
    print(f"  {'-'*72}")
 
    rows = []
    failed_ransac = 0
    failed_hough  = 0
 
    for i, fname in enumerate(images, 1):
        fpath = os.path.join(folder, fname)
 
        r = process_image(fpath, method='ransac', calib_data=calib)
        h = process_image(fpath, method='hough',  calib_data=calib)
 
        if r is None:
            failed_ransac += 1
        if h is None:
            failed_hough += 1
 
        r_angle = f"{r['angle']:.2f}" if r else "FAIL"
        r_ms    = f"{r['time_ms']:.1f}" if r else "—"
        h_angle = f"{h['angle']:.2f}" if h else "FAIL"
        h_ms    = f"{h['time_ms']:.1f}" if h else "—"
 
        print(f"  {i:<4} {fname:<35} {r_angle:>8} {r_ms:>7} {h_angle:>8} {h_ms:>7}")
 
        rows.append({
            'filename':       fname,
            'ransac_angle':   r['angle']     if r else '',
            'ransac_time_ms': r['time_ms']   if r else '',
            'ransac_cx':      r['center'][0] if r else '',
            'ransac_cy':      r['center'][1] if r else '',
            'ransac_radius':  r['radius']    if r else '',
            'ransac_value':   r['value']     if r else '',
            'hough_angle':    h['angle']     if h else '',
            'hough_time_ms':  h['time_ms']   if h else '',
            'hough_cx':       h['center'][0] if h else '',
            'hough_cy':       h['center'][1] if h else '',
            'hough_radius':   h['radius']    if h else '',
            'hough_value':    h['value']     if h else '',
        })
 
    # сохраняем CSV
    fieldnames = list(rows[0].keys())
    with open(out_csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
 
    print(f"\n  Готово. Обработано: {len(images)}")
    print(f"  RANSAC не справился: {failed_ransac}/{len(images)}")
    print(f"  Hough  не справился: {failed_hough}/{len(images)}")
    print(f"  Результаты сохранены в: {out_csv}")
 
 
# =============================================================================
# Главное меню
# =============================================================================
 
def main():
    print("=" * 50)
    print("  Считывание аналоговых манометров")
    print("  RANSAC vs Hough — сравнительный анализ")
    print("=" * 50)
 
    menu = {
        '1': ('Калибровка манометра',                    menu_calibrate),
        '2': ('Обработать одно изображение',             menu_single),
        '3': ('Сравнить методы на одном изображении',   menu_compare),
        '4': ('Обработать папку (эксперимент)',          menu_experiment),
        '5': ('Выход',                                    None),
    }
 
    while True:
        print("\nМеню:")
        for key, (label, _) in menu.items():
            print(f"  {key}. {label}")
 
        choice = input("\n Выбор: ").strip()
 
        if choice not in menu:
            print("  Неверный выбор")
            continue
 
        label, func = menu[choice]
 
        if func is None:
            print("До свидания!")
            break
 
        try:
            func()
        except KeyboardInterrupt:
            print("\n  Прервано")
        except Exception as e:
            print(f"\n  Ошибка: {e}")
 
 
if __name__ == "__main__":
    main()
 