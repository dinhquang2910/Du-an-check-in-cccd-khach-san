
from pathlib import Path
from ultralytics import YOLO


def main() -> None:
    data_yaml = Path(
        r"D:\Duancheckinkhachsanonline\Backend\yolo_pose\dataset\data.yaml"
    )

    model = YOLO("yolo11n-pose.pt")

    results = model.train(
        data=str(data_yaml),
        epochs=100,
        imgsz=640,
        batch=2,
        device=0,
        workers=0,
        patience=25,
        cache=False,
        project=str(
            Path(r"D:\Duancheckinkhachsanonline\Backend\yolo_pose\runs_pose")
        ),
        name="cccd_4corners_v3",
        exist_ok=False,
    )

    best_weights = Path(results.save_dir) / "weights" / "best.pt"
    print(f"Train xong! Trọng số tốt nhất lưu tại: {best_weights}")


if __name__ == "__main__":
    main()
