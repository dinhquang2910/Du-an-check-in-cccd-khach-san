from pathlib import Path
from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent
WEIGHTS_PATH = (
    BASE_DIR.parent / "runs" / "detect" / "train" / "weights" / "best.pt"
)
DATA_YAML = BASE_DIR.parent / "CCCD-1" / "data.yaml"

if __name__ == "__main__":
  model = YOLO(str(WEIGHTS_PATH))
  metrics = model.val(
      data=str(DATA_YAML),
      split="val",
      project=str(BASE_DIR / "eval_ketqua"),
      name="yolo_test_lan1",
  )

  print(f"Precision: {metrics.box.mp:.4f}")
  print(f"Recall:    {metrics.box.mr:.4f}")
  print(f"mAP50:     {metrics.box.map50:.4f}")
  print(f"mAP50-95:  {metrics.box.map:.4f}")