import random
import shutil
from pathlib import Path

BASE_DIR = Path(r"D:\Duancheckinkhachsanonline\Backend\yolo_pose\dataset")
IMG_DIR = BASE_DIR / "images"
LBL_DIR = BASE_DIR / "labels"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VAL_RATIO = 0.2
random.seed(42)

# Lấy danh sách ảnh đang nằm trực tiếp trong dataset\images
images = [
    p for p in sorted(IMG_DIR.iterdir())
    if p.is_file() and p.suffix.lower() in IMAGE_EXTS
]

if not images:
    raise RuntimeError("Không thấy ảnh nào nằm trực tiếp trong dataset\\images!")

random.shuffle(images)
val_count = max(1, int(len(images) * VAL_RATIO))
val_imgs = set(images[:val_count])

for split in ["train", "val"]:
    (IMG_DIR / split).mkdir(exist_ok=True)
    (LBL_DIR / split).mkdir(exist_ok=True)

moved_train = 0
moved_val = 0

for img_path in images:
    split = "val" if img_path in val_imgs else "train"
    lbl_path = LBL_DIR / f"{img_path.stem}.txt"

    shutil.move(str(img_path), str(IMG_DIR / split / img_path.name))
    if lbl_path.exists():
        shutil.move(str(lbl_path), str(LBL_DIR / split / lbl_path.name))

    if split == "val":
        moved_val += 1
    else:
        moved_train += 1

data_yaml = f"""path: {BASE_DIR.as_posix()}
train: images/train
val: images/val

kpt_shape: [4, 3]
flip_idx: [1, 0, 3, 2]

names:
  0: cccd
"""

(BASE_DIR / "data.yaml").write_text(data_yaml, encoding="utf-8")
print(f"Xong! Đã chia train: {moved_train} ảnh, val: {moved_val} ảnh và cập nhật data.yaml.")