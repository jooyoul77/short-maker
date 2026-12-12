"""랜드마크 캐시 읽기/쓰기. 캐시가 없을 때만 mediapipe FaceLandmarker(478점)로 1회 검출.
mediapipe 는 주 venv 에 없어 work/anchor_gaze_gesture/venv 로 실행:
  work/anchor_gaze_gesture/venv/Scripts/python.exe studio/anchor_tuner/landmarks.py --detect
좌표는 1080x1920 기준, 소수 1자리. 이 파일은 단독 실행되므로 패키지 내부 import 를 쓰지 않는다."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CACHE = HERE / "face_landmarks_185.json"
SOURCE = "assets/anchor/anchor_real_desk_serious_9x16.png"
MODEL = ROOT / "work/anchor_gaze_gesture/models/face_landmarker.task"
W, H = 1080, 1920

# MediaPipe FaceMesh 인덱스. L/R 은 '화면 기준' 왼쪽/오른쪽 눈
EYE_L = {"upper": [33, 246, 161, 160, 159, 158, 157, 173, 133], "lower": [33, 7, 163, 144, 145, 153, 154, 155, 133], "iris": 468, "ring": [469, 470, 471, 472]}
EYE_R = {"upper": [362, 398, 384, 385, 386, 387, 388, 466, 263], "lower": [362, 382, 381, 380, 374, 373, 390, 249, 263], "iris": 473, "ring": [474, 475, 476, 477]}
MOUTH_OUTER = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 185, 40, 39, 37, 0, 267, 269, 270, 409]
BROW_L = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
BROW_R = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148,
        176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]


def load_base_rgb():
    """원본을 1080x1920 으로 키운 RGB uint8 배열(모든 모듈이 같은 기준을 쓴다)."""
    import cv2
    img = cv2.imread(str(ROOT / SOURCE), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(SOURCE)
    if (img.shape[1], img.shape[0]) != (W, H):
        img = cv2.resize(img, (W, H), interpolation=cv2.INTER_LANCZOS4)
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def load(path=CACHE):
    import numpy as np
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return np.array(d["points"], dtype=np.float64)


def detect(model=MODEL):
    import cv2
    import mediapipe as mp
    from mediapipe.tasks import python as mpp
    from mediapipe.tasks.python import vision
    rgb = load_base_rgb()
    opts = vision.FaceLandmarkerOptions(base_options=mpp.BaseOptions(model_asset_path=str(model)), num_faces=1)
    res = vision.FaceLandmarker.create_from_options(opts).detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    if not res.face_landmarks:
        raise RuntimeError("얼굴 검출 실패")
    pts = [[round(p.x * W, 1), round(p.y * H, 1)] for p in res.face_landmarks[0]]
    return {"source": SOURCE, "size": [W, H], "method": "mediapipe_face_landmarker_478", "n": len(pts), "points": pts}


if __name__ == "__main__":
    if "--detect" in sys.argv:
        if CACHE.exists() and "--force" not in sys.argv:
            print("캐시 있음 — 재검출 안 함:", CACHE)
        else:
            d = detect()
            CACHE.write_text(json.dumps(d, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print("저장", CACHE, d["n"], "points")
