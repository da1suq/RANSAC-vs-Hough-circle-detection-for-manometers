"""
run_experiment.py — прогон всего датасета обоими методами.
 
Для каждой папки "Manom X":
    - загружает gauge_calib.json
    - прогоняет все изображения через RANSAC и Hough
    - сохраняет картинки в results/RANSAC/ и results/hough/
    - записывает все данные в results/experiment.xlsx
"""
 
import os
import cv2
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
 
from gauge_cv import process_image, load_calibration, draw_result
 
# =============================================================================
# Настройки
# =============================================================================
 
DATASET_DIR  = r"C:\Users\ARDOOR GAMING\Desktop\Проект CV\dataset"
RESULTS_DIR  = r"C:\Users\ARDOOR GAMING\Desktop\Проект CV\results"
RANSAC_DIR   = os.path.join(RESULTS_DIR, "RANSAC")
HOUGH_DIR    = os.path.join(RESULTS_DIR, "hough")
EXCEL_PATH   = os.path.join(RESULTS_DIR, "experiment.xlsx")
CALIB_FILE   = "gauge_calib.json"
IMG_EXTS     = {'.png', '.jpg', '.jpeg', '.bmp'}
 
# =============================================================================
 
def get_manom_folders(dataset_dir):
    folders = []
    for name in os.listdir(dataset_dir):
        path = os.path.join(dataset_dir, name)
        if os.path.isdir(path) and name.startswith("Manom"):
            folders.append((name, path))
    folders.sort(key=lambda x: x[0])
    return folders
 
 
def get_images(folder):
    return sorted([
        f for f in os.listdir(folder)
        if os.path.splitext(f)[1].lower() in IMG_EXTS
        and f != 'preview.jpg'
    ])
 
 
def save_result_image(result, out_path, method_label):
    img = result['img_draw'].copy()
    cv2.putText(img, method_label, (20, img.shape[0] - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)
    # cv2.imwrite не работает с кириллицей в пути — пишем через байты
    ext = os.path.splitext(out_path)[1]
    success, buf = cv2.imencode(ext, img)
    if success:
        with open(out_path, 'wb') as f:
            f.write(buf.tobytes())
 
 
def build_excel(rows):
    """
    Создаёт отформатированный Excel с результатами.
 
    Колонки:
        Манометр | Файл |
        RANSAC: угол, значение, время, центр X, центр Y |
        Hough:  угол, значение, время, центр X, центр Y |
        Разница углов
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Результаты"
 
    # --- стили ---
    header_font    = Font(name='Arial', bold=True, color='FFFFFF', size=11)
    header_fill    = PatternFill('solid', start_color='2F5496')
    group_fill     = PatternFill('solid', start_color='D9E1F2')
    fail_fill      = PatternFill('solid', start_color='FCE4D6')
    center_align   = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left_align     = Alignment(horizontal='left',   vertical='center')
    thin           = Side(style='thin', color='BFBFBF')
    border         = Border(left=thin, right=thin, top=thin, bottom=thin)
 
    # --- заголовки ---
    headers = [
        'Манометр', 'Файл',
        'RANSAC угол (°)', 'RANSAC значение', 'RANSAC время (мс)', 'RANSAC центр X', 'RANSAC центр Y',
        'Hough угол (°)',  'Hough значение',  'Hough время (мс)',  'Hough центр X',  'Hough центр Y',
        'Разница углов (°)',
    ]
    col_widths = [14, 28, 17, 16, 18, 14, 14, 16, 15, 17, 14, 14, 18]
 
    ws.row_dimensions[1].height = 36
    for col_i, (h, w) in enumerate(zip(headers, col_widths), 1):
        cell = ws.cell(row=1, column=col_i, value=h)
        cell.font      = header_font
        cell.fill      = header_fill
        cell.alignment = center_align
        cell.border    = border
        ws.column_dimensions[get_column_letter(col_i)].width = w
 
    # --- данные ---
    prev_manom = None
    fill_alt   = False
 
    for row_i, r in enumerate(rows, 2):
        if r['manom'] != prev_manom:
            prev_manom = r['manom']
            fill_alt   = not fill_alt
        row_fill = group_fill if fill_alt else None
 
        ransac_ok = r['ransac_angle'] != ''
        hough_ok  = r['hough_angle']  != ''
 
        values = [
            r['manom'],
            r['filename'],
            round(r['ransac_angle'], 2)   if ransac_ok else 'FAIL',
            r['ransac_value']              if ransac_ok else 'FAIL',
            round(r['ransac_time_ms'], 1)  if ransac_ok else 'FAIL',
            round(r['ransac_cx'], 1)       if ransac_ok else 'FAIL',
            round(r['ransac_cy'], 1)       if ransac_ok else 'FAIL',
            round(r['hough_angle'], 2)     if hough_ok  else 'FAIL',
            r['hough_value']               if hough_ok  else 'FAIL',
            round(r['hough_time_ms'], 1)   if hough_ok  else 'FAIL',
            round(r['hough_cx'], 1)        if hough_ok  else 'FAIL',
            round(r['hough_cy'], 1)        if hough_ok  else 'FAIL',
            '',  # разница — формулой ниже
        ]
 
        for col_i, val in enumerate(values, 1):
            cell           = ws.cell(row=row_i, column=col_i, value=val)
            cell.border    = border
            cell.alignment = center_align if col_i != 2 else left_align
            cell.font      = Font(name='Arial', size=10)
 
            # подсветка FAIL
            if val == 'FAIL':
                cell.fill = fail_fill
            elif row_fill:
                cell.fill = row_fill
 
        # формула разницы углов (только если оба метода сработали)
        if ransac_ok and hough_ok:
            diff_cell           = ws.cell(row=row_i, column=13)
            diff_cell.value     = f'=ABS(C{row_i}-H{row_i})'
            diff_cell.font      = Font(name='Arial', size=10)
            diff_cell.alignment = center_align
            diff_cell.border    = border
            if row_fill:
                diff_cell.fill = row_fill
 
    # --- строка итогов ---
    last_row = len(rows) + 2
    ws.row_dimensions[last_row].height = 24
 
    summary_labels = {
        1: 'ИТОГО / СРЕДНЕЕ',
        3: f'=AVERAGEIF(C2:C{last_row-1},"<>FAIL",C2:C{last_row-1})',
        5: f'=AVERAGEIF(E2:E{last_row-1},"<>FAIL",E2:E{last_row-1})',
        8: f'=AVERAGEIF(H2:H{last_row-1},"<>FAIL",H2:H{last_row-1})',
        10: f'=AVERAGEIF(J2:J{last_row-1},"<>FAIL",J2:J{last_row-1})',
        13: f'=AVERAGE(M2:M{last_row-1})',
    }
    sum_font = Font(name='Arial', bold=True, size=10)
    sum_fill = PatternFill('solid', start_color='E2EFDA')
 
    for col_i in range(1, 14):
        cell           = ws.cell(row=last_row, column=col_i)
        cell.value     = summary_labels.get(col_i, '')
        cell.font      = sum_font
        cell.fill      = sum_fill
        cell.border    = border
        cell.alignment = center_align
 
    # --- второй лист: сводка по манометрам ---
    ws2 = wb.create_sheet("Сводка по манометрам")
    ws2.column_dimensions['A'].width = 16
    ws2.column_dimensions['B'].width = 18
    ws2.column_dimensions['C'].width = 18
    ws2.column_dimensions['D'].width = 20
    ws2.column_dimensions['E'].width = 20
 
    ws2_headers = ['Манометр', 'Фото', 'RANSAC успех', 'Hough успех', 'Сред. разница углов']
    for col_i, h in enumerate(ws2_headers, 1):
        cell           = ws2.cell(row=1, column=col_i, value=h)
        cell.font      = header_font
        cell.fill      = header_fill
        cell.alignment = center_align
        cell.border    = border
 
    # группируем по манометру
    from collections import defaultdict
    manom_rows = defaultdict(list)
    for r in rows:
        manom_rows[r['manom']].append(r)
 
    for row_i, (manom, mrows) in enumerate(sorted(manom_rows.items()), 2):
        n_total       = len(mrows)
        n_ransac_ok   = sum(1 for r in mrows if r['ransac_angle'] != '')
        n_hough_ok    = sum(1 for r in mrows if r['hough_angle']  != '')
        diffs         = [
            abs(r['ransac_angle'] - r['hough_angle'])
            for r in mrows
            if r['ransac_angle'] != '' and r['hough_angle'] != ''
        ]
        avg_diff = round(sum(diffs) / len(diffs), 2) if diffs else '—'
 
        for col_i, val in enumerate([manom, n_total, f'{n_ransac_ok}/{n_total}',
                                      f'{n_hough_ok}/{n_total}', avg_diff], 1):
            cell           = ws2.cell(row=row_i, column=col_i, value=val)
            cell.font      = Font(name='Arial', size=10)
            cell.alignment = center_align
            cell.border    = border
 
    ws.freeze_panes = 'A2'
    ws2.freeze_panes = 'A2'
 
    wb.save(EXCEL_PATH)
    print(f"  Excel сохранён: {EXCEL_PATH}")
 
 
# =============================================================================
 
def main():
    # создаём папки результатов
    os.makedirs(RANSAC_DIR, exist_ok=True)
    os.makedirs(HOUGH_DIR,  exist_ok=True)
 
    folders = get_manom_folders(DATASET_DIR)
    if not folders:
        print(f"Папки 'Manom X' не найдены в: {DATASET_DIR}")
        return
 
    print(f"Найдено манометров: {len(folders)}")
    print("=" * 65)
 
    rows          = []
    total_imgs    = 0
    fail_ransac   = 0
    fail_hough    = 0
 
    for manom_name, manom_path in folders:
        calib_path = os.path.join(manom_path, CALIB_FILE)
        if not os.path.exists(calib_path):
            print(f"[{manom_name}] нет калибровки — пропускаю")
            continue
 
        calib  = load_calibration(calib_path)
        images = get_images(manom_path)
 
        if not images:
            print(f"[{manom_name}] нет изображений — пропускаю")
            continue
 
        print(f"\n[{manom_name}]  {len(images)} фото  "
              f"шкала {calib['value_min']}–{calib['value_max']} {calib['unit']}")
        print(f"  {'Файл':<30} {'RANSAC°':>8} {'R.мс':>7}  {'Hough°':>8} {'H.мс':>7}")
        print(f"  {'-'*62}")
 
        for fname in images:
            fpath = os.path.join(manom_path, fname)
            stem  = os.path.splitext(fname)[0]
 
            # --- RANSAC ---
            try:
                r = process_image(fpath, method='ransac', calib_data=calib)
            except Exception as e:
                print(f"  ⚠️ RANSAC exception на {fname}: {e}")
                r = None
            if r is None:
                fail_ransac += 1
                r_angle, r_ms, r_val, r_cx, r_cy = '', '', '', '', ''
            else:
                r_angle = r['angle']
                r_ms    = r['time_ms']
                r_val   = r['value']
                r_cx    = r['center'][0]
                r_cy    = r['center'][1]
                out_path = os.path.join(RANSAC_DIR, f"{manom_name}_{stem}.png")
                save_result_image(r, out_path, 'RANSAC')
 
            # --- Hough ---
            try:
                h = process_image(fpath, method='hough', calib_data=calib)
            except Exception as e:
                print(f"  ⚠️ Hough exception на {fname}: {e}")
                h = None
            if h is None:
                fail_hough += 1
                h_angle, h_ms, h_val, h_cx, h_cy = '', '', '', '', ''
            else:
                h_angle = h['angle']
                h_ms    = h['time_ms']
                h_val   = h['value']
                h_cx    = h['center'][0]
                h_cy    = h['center'][1]
                out_path = os.path.join(HOUGH_DIR, f"{manom_name}_{stem}.png")
                save_result_image(h, out_path, 'Hough')
 
            # консоль
            ra_str = f"{r_angle:.2f}" if r_angle != '' else 'FAIL'
            rm_str = f"{r_ms:.1f}"    if r_ms    != '' else '—'
            ha_str = f"{h_angle:.2f}" if h_angle != '' else 'FAIL'
            hm_str = f"{h_ms:.1f}"    if h_ms    != '' else '—'
            print(f"  {fname:<30} {ra_str:>8} {rm_str:>7}  {ha_str:>8} {hm_str:>7}")
 
            rows.append({
                'manom':          manom_name,
                'filename':       fname,
                'ransac_angle':   r_angle,
                'ransac_value':   r_val,
                'ransac_time_ms': r_ms,
                'ransac_cx':      r_cx,
                'ransac_cy':      r_cy,
                'hough_angle':    h_angle,
                'hough_value':    h_val,
                'hough_time_ms':  h_ms,
                'hough_cx':       h_cx,
                'hough_cy':       h_cy,
            })
            total_imgs += 1
 
    # --- итоги в консоль ---
    print("\n" + "=" * 65)
    print(f"Обработано изображений : {total_imgs}")
    print(f"RANSAC не справился    : {fail_ransac}/{total_imgs}")
    print(f"Hough  не справился    : {fail_hough}/{total_imgs}")
    print(f"Картинки сохранены в   : {RESULTS_DIR}")
 
    # --- Excel ---
    if rows:
        print("\nСоздаю Excel...")
        build_excel(rows)
 
    print("\nГотово!")
 
 
if __name__ == "__main__":
    main()