from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from ultralytics import YOLO
import cv2
import numpy as np
import easyocr
import re
import unicodedata
import time
from pathlib import Path
import gc
import torch

POSE_WEIGHTS_PATH = Path(
    r"D:\Duancheckinkhachsanonline\Backend\yolo_pose\runs_pose\cccd_4corners_v3\weights\best.pt"
)
_pose_model = None


def get_pose_model():
    global _pose_model
    if _pose_model is None:
        print("Đang khởi tạo YOLO11-Pose 4 góc...")
        _pose_model = YOLO(str(POSE_WEIGHTS_PATH))
    return _pose_model


torch.set_num_threads(1)

_yolo_model = None
_ocr_reader = None


def release_temp_memory():
    gc.collect()


app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok"}


def get_yolo_model():
    global _yolo_model
    if _yolo_model is None:
        print("Đang khởi tạo YOLO...")
        _yolo_model = YOLO("runs/detect/train/weights/best.pt")
    return _yolo_model


def get_ocr_reader():
    global _ocr_reader

    if _ocr_reader is None:
        use_gpu = torch.cuda.is_available()

        print("Đang khởi tạo EasyOCR...")
        print("Sử dụng GPU:", use_gpu)

        if use_gpu:
            print("Tên GPU:", torch.cuda.get_device_name(0))

        _ocr_reader = easyocr.Reader(["vi", "en"], gpu=use_gpu, quantize=not use_gpu)

        print("EasyOCR đã sẵn sàng")

    return _ocr_reader


def chuan_hoa(text):
    text = str(text).lower().strip()
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    text = text.replace("đ", "d")
    return re.sub(r"\s+", " ", text).strip()


def clean_address_line(text):
    text = str(text).strip()

    text = re.sub(
        r"(?i)^(?:noi\s*thuong\s*tru|n[ơo]i\s*th[ưươ]ng\s*tr[úu]|que\s*quan|qu[eê]\s*qu[aá]n|place\s*of\s*origin|place\s*of\s*residence|qu[ôo]c\s*t[ịi]ch|gi[ớo]i\s*t[íi]nh)[\s:/\\-]+",
        "",
        text,
    )

    text = re.sub(
        r"(?i)\b(?:noi\s*thuong\s*tru|n[ơo]i\s*th[ưươ]ng\s*tr[úu]|que\s*quan|qu[eê]\s*qu[aá]n|place\s*o[f/]?\s*origin|origin|quo\s*quan|place\s*o[f/]?\s*residence|residence|qu[ôo]c\s*t[ịi]ch|nationality|nauonality|gi[ớo]i\s*t[íi]nh|sex|c[o0]\s*gia\s*tr?[iị]|den\s*ngay|expiry)\b[:\-/]*",
        "",
        text,
    )
    text = re.sub(r"(?i)\b(Plecodonin|Plsce|resdenc|residence)\b", "", text)
    text = re.sub(r"\b\d{1,3}[/.-]\d{1,3}[/.-]\d{2,4}\b", "", text)
    text = re.sub(r"\b\d{1,2}/\d{4}\b", "", text)
    text = re.sub(r"\b(2025|2026|2030|2031|2035|2040)\b", "", text)

    text = re.sub(r"\s+", " ", text)
    return text.strip(" :.-/,;")


def can_chinh_anh_nghieng(anh_cat):
    try:
        h_orig, w_orig = anh_cat.shape[:2]

        padding = 150

        padded = cv2.copyMakeBorder(
            anh_cat,
            padding,
            padding,
            padding,
            padding,
            cv2.BORDER_CONSTANT,
            value=[255, 255, 255],
        )

        gray = cv2.cvtColor(padded, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)

        _, thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

        contours, _ = cv2.findContours(
            thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        if contours:
            largest_cnt = max(contours, key=cv2.contourArea)
            rect = cv2.minAreaRect(largest_cnt)
            angle = rect[2]

            if angle < -45:
                angle = 90 + angle

            if 0.5 < abs(angle) < 45:
                h, w = padded.shape[:2]
                center = (w // 2, h // 2)

                M = cv2.getRotationMatrix2D(center, angle, 1.0)

                anh_xoay = cv2.warpAffine(
                    padded,
                    M,
                    (w, h),
                    flags=cv2.INTER_CUBIC,
                    borderMode=cv2.BORDER_CONSTANT,
                    borderValue=(255, 255, 255),
                )

                return anh_xoay

    except Exception as e:
        print("Lỗi xoay ảnh nghiêng:", str(e))

    return anh_cat


def gom_nhom_dong_ocr(ocr_results, y_tolerance=12):
    boxes = []
    for item in ocr_results:
        box = item[0]
        text = item[1].strip()
        if not text:
            continue
        pts = np.array(box, dtype=np.int32)
        x_min = np.min(pts[:, 0])
        y_min = np.min(pts[:, 1])
        x_max = np.max(pts[:, 0])
        y_max = np.max(pts[:, 1])
        boxes.append(
            {
                "x1": x_min,
                "y1": y_min,
                "x2": x_max,
                "y2": y_max,
                "text": text,
                "cy": (y_min + y_max) / 2,
            }
        )

    boxes = sorted(boxes, key=lambda b: b["cy"])
    lines = []
    current_line = []

    for box in boxes:
        if not current_line:
            current_line.append(box)
        else:
            avg_cy = sum(b["cy"] for b in current_line) / len(current_line)
            if abs(box["cy"] - avg_cy) <= y_tolerance:
                current_line.append(box)
            else:
                current_line = sorted(current_line, key=lambda b: b["x1"])
                lines.append(current_line)
                current_line = [box]

    if current_line:
        current_line = sorted(current_line, key=lambda b: b["x1"])
        lines.append(current_line)

    formatted_lines = []
    for line in lines:
        line_text = " ".join([b["text"] for b in line])
        avg_y = sum(b["cy"] for b in line) / len(line)
        formatted_lines.append({"text": line_text, "y": avg_y})

    return formatted_lines


# bóc tách thông tin


def phan_tich_cccd_lines(formatted_lines):
    full_name = ""
    id_number = ""
    dob = ""
    gender = "Nam"
    nationality = "Việt Nam"
    hometown_lines = []
    address_lines = []

    line_texts = [item["text"] for item in formatted_lines]
    norm_lines = [chuan_hoa(l) for l in line_texts]

    # Tìm số CCCD
    for line in line_texts:
        clean_digits = re.sub(r"\D", "", line)
        if len(clean_digits) == 12:
            id_number = clean_digits
            break
    if not id_number:
        for line in line_texts:
            match = re.search(r"\b\d{12}\b", line)
            if match:
                id_number = match.group(0)
                break

    # Tìm Ngày sinh
    for line in line_texts:
        match = re.search(r"(\d{2})[/. -](\d{2})[/. -](\d{4})", line)
        if match:
            if not any(k in chuan_hoa(line) for k in ["den", "gia tri", "expiry"]):
                dob = f"{match.group(1)}/{match.group(2)}/{match.group(3)}"
                break

    # Tìm Giới tính
    for n_line in norm_lines:
        if "gioi tinh" in n_line or "sex" in n_line:
            if re.search(r"\bnu\b", n_line):
                gender = "Nữ"
                break
            elif re.search(r"\bnam\b", n_line):
                gender = "Nam"
                break

    # Tìm Quốc tịch
    for n_line in norm_lines:
        if "viet" in n_line or "nam" in n_line or "v.nam" in n_line:
            nationality = "Việt Nam"
            break

    # Tìm Họ và tên
    name_idx = -1
    for i, n_line in enumerate(norm_lines):
        if (
            "ho va ten" in n_line
            or "full name" in n_line
            or ("ho" in n_line and "ten" in n_line)
        ):
            if i + 1 < len(line_texts):
                next_line = line_texts[i + 1].strip()
                if not any(
                    kw in chuan_hoa(next_line)
                    for kw in ["ngay sinh", "date", "so", "no", "gioi tinh"]
                ):
                    full_name = clean_address_line(next_line).upper()
                    name_idx = i + 1
                    break

    if not full_name:
        for i, line in enumerate(line_texts):
            cleaned = clean_address_line(line)
            words = cleaned.split()
            if (
                2 <= len(words) <= 5
                and cleaned.isupper()
                and not any(char.isdigit() for char in cleaned)
            ):
                n_clean = chuan_hoa(cleaned)
                excluded = [
                    "cong hoa",
                    "xa hoi",
                    "chu nghia",
                    "viet nam",
                    "doc lap",
                    "tu do",
                    "hanh phuc",
                    "can cuoc",
                    "cong dan",
                    "citizen",
                    "identity",
                    "card",
                ]
                if not any(ex in n_clean for ex in excluded):
                    full_name = cleaned
                    name_idx = i
                    break

    # quê quán thường trú

    hometown_lines = []
    address_lines = []

    current_address_type = None

    def tach_noi_dung_sau_nhan(text, address_type):
        text = text.strip()

        if address_type == "hometown":
            patterns = [
                r"^\s*quê\s*[, ]*\s*quán\s*(?:/\s*place\s+of\s+origin)?\s*[:：-]?\s*",
                r"^\s*place\s+of\s+origin\s*[:：-]?\s*",
                r"^\s*1 Place\s+of '\s*",
            ]
        else:
            patterns = [
                r"^\s*nơi\s+thường\s+trú\s*(?:/\s*place\s+of\s+residence)?\s*[:：-]?\s*",
                r"^\s*Nơi\s+thường\s+trú\s*(?:/\s*Place\s+of\s+residonce)?\s*[:：-]?\s*",
                r"^\s*noi\s+thường\s+trú\s*(?:/\s*place\s+af\s+residence)?\s*[:：-]?\s*",
                r"^\s*place\s+of\s+residence\s*[:：-]?\s*",
                r"^\s*/\s*Place\s+of\s+residonce\s*[:：-]?\s*",
            ]

        for pattern in patterns:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE)
            # test
        for pattern in patterns:
            result = re.sub(pattern, "", text, flags=re.IGNORECASE)

            print("PATTERN:", pattern)
            print("TRƯỚC:", repr(text))
            print("SAU:", repr(result))

            text = result

        return clean_address_line(text)

    def them_dong_dia_chi(target_list, text):
        text = text.strip(" \t:/\\-–—,;.")

        if not text:
            return

        digits_only = re.sub(r"[\s,.;:/\-–—]", "", text)

        if not digits_only or digits_only.isdigit():
            return

        meaningful_chars = re.sub(r"\W", "", text, flags=re.UNICODE)

        if len(meaningful_chars) < 2:
            return

        if text not in target_list:
            target_list.append(text)

    for i, line in enumerate(line_texts):
        normalized = chuan_hoa(line)

        if (
            "noi thuong tru" in normalized
            or "place of residence" in normalized
            or "plsce 0 resdenc" in normalized
        ):
            current_address_type = "address"

            value = tach_noi_dung_sau_nhan(line, "address")
            them_dong_dia_chi(address_lines, value)
            continue

        if (
            "que quan" in normalized
            or "quo quan" in normalized
            or "place of origin" in normalized
        ):
            current_address_type = "hometown"

            value = tach_noi_dung_sau_nhan(line, "hometown")
            them_dong_dia_chi(hometown_lines, value)
            continue

        if current_address_type is None:
            continue

        if any(
            keyword in normalized
            for keyword in [
                "co gia tri",
                "co gia tri den",
                "date of expiry",
                "expiry",
                "ngay het han",
            ]
        ):
            if current_address_type == "address" and i + 1 < len(line_texts):
                next_line = line_texts[i + 1]

                remaining = re.sub(r"(?i)date\s+of\s+expiry|expiry", "", next_line)

                remaining = re.sub(
                    r"\b\d{1,2}[/. -]\d{1,2}[/. -]\d{4}\b", "", remaining
                )

                them_dong_dia_chi(address_lines, remaining)

            current_address_type = None
            continue

        if any(
            keyword in normalized
            for keyword in [
                "ngay cap",
                "date of issue",
                "gioi tinh",
                "quoc tich",
                "nationality",
            ]
        ):
            current_address_type = None
            continue

        if current_address_type == "hometown":
            them_dong_dia_chi(hometown_lines, line)

        elif current_address_type == "address":
            them_dong_dia_chi(address_lines, line)

    hometown = ", ".join(hometown_lines)
    address = ", ".join(address_lines)

    return {
        "fullName": full_name,
        "idNumber": id_number,
        "dateOfBirth": dob,
        "gender": gender,
        "nationality": nationality,
        "hometown": hometown,
        "address": address,
    }


# xử lý xoay ảnh
def order_quad_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    diff = np.diff(pts, axis=1).reshape(-1)

    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def warp_four_points(image, pts):

    src = np.array(pts, dtype=np.float32)

    if src.shape != (4, 2):
        return None

    h, w = image.shape[:2]

    if np.any(src[:, 0] < 0) or np.any(src[:, 0] >= w):
        return None

    if np.any(src[:, 1] < 0) or np.any(src[:, 1] >= h):
        return None

    # Tính kích thước 4 cạnh
    width_top = np.linalg.norm(src[1] - src[0])
    width_bottom = np.linalg.norm(src[2] - src[3])

    height_left = np.linalg.norm(src[3] - src[0])
    height_right = np.linalg.norm(src[2] - src[1])

    out_width = int(max(width_top, width_bottom))
    out_height = int(max(height_left, height_right))

    if out_width < 10 or out_height < 10:
        return None

    center = np.mean(src, axis=0)

    scale = 1.03
    src_expanded = center + (src - center) * scale

    src_expanded[:, 0] = np.clip(src_expanded[:, 0], 0, w - 1)
    src_expanded[:, 1] = np.clip(src_expanded[:, 1], 0, h - 1)

    dst = np.array(
        [
            [0, 0],
            [out_width - 1, 0],
            [out_width - 1, out_height - 1],
            [0, out_height - 1],
        ],
        dtype=np.float32,
    )

    matrix = cv2.getPerspectiveTransform(src_expanded, dst)

    warped = cv2.warpPerspective(
        image,
        matrix,
        (out_width, out_height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )

    return warped


def align_cccd_with_pose(image, conf=0.25):

    try:
        results = get_pose_model().predict(
            source=image, conf=conf, imgsz=640, verbose=False
        )

        if not results:
            return None

        result = results[0]

        if result.keypoints is None:
            return None

        if len(result.keypoints.xy) == 0:
            return None

        if result.boxes is not None and len(result.boxes) > 0:
            best_idx = int(result.boxes.conf.argmax().item())
        else:
            return None

        # Lấy 4 tọa độ
        kpts_xy = result.keypoints.xy[best_idx].cpu().numpy()

        if result.keypoints.conf is None:
            return None

        kpts_conf = result.keypoints.conf[best_idx].cpu().numpy()

        print("Tọa độ 4 góc:", kpts_xy)
        print("Confidence 4 góc:", kpts_conf)

        # Kiểm tra đủ 4 điểm
        if len(kpts_xy) != 4:
            return None

        if np.any(kpts_conf < 0.5):
            print("Không đủ 4 góc cccd, giữ nguyên")
            return None
        debug_pose = image.copy()

        for i, (x, y) in enumerate(kpts_xy):
            cv2.circle(debug_pose, (int(x), int(y)), 10, (0, 0, 255), -1)
            cv2.putText(
                debug_pose,
                str(i + 1),
                (int(x) + 10, int(y)),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 0, 255),
                2,
            )

        return warp_four_points(image, kpts_xy)

    except Exception as e:
        print("Lỗi YOLO Pose:", str(e))

        return None


@app.post("/api/nhan-dien-cccd")
async def nhan_dien_cccd(file: UploadFile = File(...)):
    print("FASTAPI ĐÃ NHẬN REQUEST", flush=True)
    try:
        contents = await file.read()
        if not contents:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "Không tìm thấy file ảnh"},
            )

        npimg = np.frombuffer(contents, np.uint8)
        img = cv2.imdecode(npimg, cv2.IMREAD_COLOR)

        if img is None:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "File ảnh bị lỗi"},
            )

        results = get_yolo_model()(img, conf=0.30, imgsz=960, verbose=False)

        boxes = results[0].boxes

        if boxes is None or len(boxes) == 0:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "message": "Không nhận diện được CCCD. Vui lòng chụp lại ảnh rõ nét",
                },
            )

        all_boxes = boxes.xyxy.cpu().numpy()

        x1 = float(all_boxes[:, 0].min())
        y1 = float(all_boxes[:, 1].min())
        x2 = float(all_boxes[:, 2].max())
        y2 = float(all_boxes[:, 3].max())

        box_width = x2 - x1
        box_height = y2 - y1
        # mở rộng viền
        padding_x = int(box_width * 0.60)
        padding_y = int(box_height * 0.70)

        height, width = img.shape[:2]

        x1 = max(0, int(x1 - padding_x))
        y1 = max(0, int(y1 - padding_y))
        x2 = min(width, int(x2 + padding_x))
        y2 = min(height, int(y2 + padding_y))

        # cắt ảnh
        anh_cccd = img[y1:y2, x1:x2]

        if anh_cccd.size == 0:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "Không thể cắt vùng CCCD"},
            )

        print("Kích thước ảnh crop:", anh_cccd.shape)

        start_time = time.time()
        anh_aligned = align_cccd_with_pose(anh_cccd)
        if anh_aligned is not None:
            anh_cccd = anh_aligned
            print("Đã căn chỉnh 4 góc ")
        else:
            print("Ảnh không đủ 4 góc, giữ nguyên ảnh crop")
        end_time = time.time()
        dotime = end_time - start_time
        print(f"Thời gian căn chỉnh ảnh: {dotime:.2f} giây")

        # Phóng to ảnh
        start_time = time.time()
        anh_cccd = cv2.resize(anh_cccd, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        end_time = time.time()
        dotime = end_time - start_time
        print(f"Thời gian phóng to ảnh: {dotime:.2f} giây")

        print("Bắt đầu đọc thông tin", flush=True)
        start_time = time.time()
        ocr_results = get_ocr_reader().readtext(anh_cccd, detail=1, paragraph=False)
        print("đọc xong", flush=True)
        end_time = time.time()
        dotime = end_time - start_time
        print(f"Thời gian đọc thông tin: {dotime:.2f} giây")

        # Gom nhóm từ thành các dòng văn bản kèm tọa độ
        start_time = time.time()
        formatted_lines = gom_nhom_dong_ocr(ocr_results, y_tolerance=20)
        end_time = time.time()
        dotime = end_time - start_time
        print(f"Thời gian gom nhóm: {dotime:.2f} giây")

        print("\nKết quả gom nhóm")
        for i, item in enumerate(formatted_lines):
            print(f"[{i}] (y={item['y']:.1f}) {item['text']}")

        # Phân tích và bóc tách thông tin
        start_time = time.time()
        data = phan_tich_cccd_lines(formatted_lines)
        end_time = time.time()
        dotime = end_time - start_time
        print(f"Thời gian bóc tách dữ liệu: {dotime:.2f} giây")

        print("Dữ liệu trả về")
        for key, value in data.items():
            print(f"{key}: {value}")

        release_temp_memory()
        return {"success": True, "data": data}

    except Exception as e:
        print("Lỗi nhận diện CCCD:", str(e))
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Lỗi xử lý ảnh CCCD",
                "error": str(e),
            },
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=5000, reload=True)
