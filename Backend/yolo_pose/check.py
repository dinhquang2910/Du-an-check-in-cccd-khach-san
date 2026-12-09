
from ultralytics import YOLO
import cv2
from pathlib import Path

# Đường dẫn model vừa train
model_path = Path(
    r"D:\Duancheckinkhachsanonline\Backend\yolo_pose\runs_pose\cccd_4corners_v3\weights\best.pt"
)

# Đường dẫn một ảnh CCCD thực tế chưa dùng để train
image_path = Path(
    r"D:\Duancheckinkhachsanonline\Backend\CCCD-1\valid\images\img1615_jpg.rf.2b12c681f11452e98606826ec73480be.jpg"
)

model = YOLO(str(model_path))

results = model.predict(
    source=str(image_path),
    imgsz=640,
    conf=0.25,
    device=0,
    verbose=False
)

for result in results:
    if result.keypoints is None or len(result.keypoints) == 0:
        print("Không phát hiện được CCCD!")
        continue

    points = result.keypoints.xy[0].cpu().numpy()
    confidences = result.keypoints.conf[0].cpu().numpy()

    print("\n===== KẾT QUẢ 4 KEYPOINT =====")

    names = [
        "Trên trái",
        "Trên phải",
        "Dưới phải",
        "Dưới trái"
    ]

    for name, point, score in zip(names, points, confidences):
        x, y = point
        print(
            f"{name}: x={x:.2f}, y={y:.2f}, "
            f"confidence={score:.4f}"
        )

    # Vẽ kết quả dự đoán
    annotated = result.plot()

    output_path = "best_pose_result.jpg"
    cv2.imwrite(output_path, annotated)

    print(f"\nĐã lưu ảnh kết quả: {output_path}")
