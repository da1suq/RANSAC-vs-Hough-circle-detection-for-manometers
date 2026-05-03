Автоматическое считывание аналоговых манометров

Учебно-научный проект по компьютерному зрению. Система автоматически определяет показания аналоговых манометров по фотографии и сравнивает два метода детекции окружности циферблата.

⸻

📌 Задача

Сравнить классические алгоритмы компьютерного зрения для автоматизации считывания аналоговых манометров:

* RANSAC — собственная реализация на Python + ускорение на C++ (pybind11, ~100×)
* Hough Circle Transform — реализация на базе OpenCV

⸻

⚙️ Pipeline

Изображение
→ Предобработка (Grayscale, Blur, Canny)
→ Детекция окружности (RANSAC или Hough)
→ Детекция стрелки (HoughLinesP)
→ Вычисление угла (0° = вниз, по часовой стрелке)
→ Перевод в давление (МПа)

⸻

🗂 Структура проекта

├── gauge_cv.py         Библиотека: предобработка, оба метода, детекция стрелки
├── main.py             Консольное меню
├── calibrate_all.py    Калибровка 20 манометров
├── run_experiment.py   Батч-обработка → results/ + experiment.xlsx
├── annotate.py         Разметка ground truth (OpenCV GUI)
├── ransac_circle.cpp   C++ реализация RANSAC (pybind11)
└── setup.py            Сборка C++ модуля

⸻

🚀 Установка

1. Установка зависимостей

pip install opencv-python numpy openpyxl pybind11

2. Сборка C++ модуля (опционально)

Требуется x64 Native Tools Command Prompt for VS 2022

python setup.py build_ext --inplace

⸻

🧪 Эксперименты

* Сравнение точности и скорости RANSAC vs Hough
* Батч-обработка изображений
* Сохранение результатов в results/ и experiment.xlsx

⸻

🛠 Технологии

* Python
* OpenCV
* NumPy
* C++
* pybind11
* openpyxl

⸻

👨‍💻 Авторы

* Алексей Пахомов — RANSAC, pipeline, C++ ускорение, эксперимент
* Ярослав Макаров — Hough Circle Transform, GUI, видео-режим


