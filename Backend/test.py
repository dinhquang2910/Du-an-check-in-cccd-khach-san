from pathlib import Path
import cv2
import easyocr
import torch

# Giữ giống cấu hình CPU của bạn
torch.set_num_threads(1)

BASE_DIR = Path(__file__).resolve().parent
IMG_PATH = BASE_DIR / "CCCD-1" / "valid" / "images" / "img1291_jpg.rf.3e9ea131b74f7aa7a79b7148cee3942c.jpg"


def prep_for_ocr(img_bgr):
  h, w = img_bgr.shape[:2]
  # Đưa chiều cao vùng chữ lên khoảng 64px để nét chữ rõ hơn
  target_h = 64.0
  scale = target_h / max(h, 1)
  scale = max(1.5, min(scale, 4.0))
  resized = cv2.resize(
      img_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
  )

  # Cân bằng độ sáng nhẹ bằng CLAHE trên kênh L
  lab = cv2.cvtColor(resized, cv2.COLOR_BGR2LAB)
  l, a, b = cv2.split(lab)
  clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
  l = clahe.apply(l)
  return cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)


img = cv2.imread(str(IMG_PATH))
if img is None:
  print(f"Không tìm thấy ảnh tại: {IMG_PATH}")
  raise SystemExit(1)

print(f"Kích thước ảnh gốc: {img.shape[1]}x{img.shape[0]}")

reader = easyocr.Reader(["vi", "en"], gpu=False, quantize=True)

# 1. Test đọc thẳng ảnh gốc (không xử lý)
raw_res = reader.readtext(img, detail=1, paragraph=False)
print("\n--- [1] Đọc thẳng ảnh gốc ---")
for _, text, conf in raw_res:
  print(f"conf={conf:.2f} | {text}")

# 2. Test đọc ảnh sau khi resize + CLAHE + nới ngưỡng CRAFT
proc = prep_for_ocr(img)
proc_res = reader.readtext(
    proc, detail=1, paragraph=False, text_threshold=0.5, low_text=0.3
)
print("\n--- [2] Đọc sau resize + CLAHE ---")
for _, text, conf in proc_res:
  print(f"conf={conf:.2f} | {text}")