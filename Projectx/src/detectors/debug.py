import cv2
import numpy as np

# --- Шаг 1: Загружаем изображение ---
img_path = "E:\\Projectx\\hpscryde.png"  # путь к твоему изображению
img = cv2.imread(img_path)
if img is None:
    raise FileNotFoundError(f"Файл {img_path} не найден")

# --- Шаг 2: Увеличиваем изображение ---
scale = 9
img_large = cv2.resize(
    img, (img.shape[1] * scale, img.shape[0] * scale), interpolation=cv2.INTER_NEAREST
)

picked_color = None


# --- Функция для поиска пикселей строго определенного цвета ---
def highlight_color_areas_exact(image, color):
    """
    image - изображение (BGR)
    color - выбранный цвет (BGR)
    """
    # Создаем маску точного совпадения
    mask = cv2.inRange(image, color, color)

    # Находим контуры на маске
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    result_img = image.copy()

    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if w > 0 or h > 0:
            cv2.rectangle(result_img, (x, y), (x + w, y + h), (0, 255, 0), 2)

    return result_img


# --- Обработчик клика мыши ---
def pick_color(event, x, y, flags, param):
    global picked_color
    if event == cv2.EVENT_LBUTTONDOWN:
        picked_color = img_large[y, x]
        print(f"Выбранный цвет BGR: {picked_color}")

        color_square = np.zeros((200, 200, 3), dtype=np.uint8)
        color_square[:] = picked_color
        cv2.imshow("Picked Color", color_square)

        highlighted_img = highlight_color_areas_exact(img_large, picked_color)
        cv2.imshow("Highlighted Areas", highlighted_img)


# --- Показываем увеличенное изображение ---
cv2.imshow("Large Image", img_large)
cv2.setMouseCallback("Large Image", pick_color)

print("Нажмите на изображение, чтобы выбрать цвет...")
cv2.waitKey(0)
cv2.destroyAllWindows()
