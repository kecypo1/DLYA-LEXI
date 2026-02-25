import cv2
import numpy as np
import easyocr

# Настройки
EXT_THRESHOLD = 0.15
SCALE = 5
ADJUST_CONTRAST = 1.2
SHARPEN = True

# Инициализация OCR
reader = easyocr.Reader(["en"], gpu=False)

# Загружаем изображение
img_path = "E:\\Projectx\\hp3.png"  # замените на ваш скриншот
img = cv2.imread(img_path)
region = img  # здесь можно выбрать подрегион, например с помощью координат

# --- Обработка изображения ---
proc = region.copy()

# масштабирование
proc = cv2.resize(proc, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)

# контраст
proc = cv2.convertScaleAbs(proc, alpha=ADJUST_CONTRAST)

# резкость
if SHARPEN:
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    proc = cv2.filter2D(proc, -1, kernel)

# --- Отображение обработанного изображения ---
cv2.imshow("Processed Region", proc)
cv2.waitKey(0)
cv2.destroyAllWindows()

# --- OCR ---
results = reader.readtext(proc, detail=1, text_threshold=EXT_THRESHOLD)

print("--- OCR РЕЗУЛЬТАТ ---")
for bbox, text, conf in results:
    print(f"Текст: '{text}', Уверенность: {conf:.2f}")
