"""
mocap_sender.py  —  MediaPipe Tasks API version (0.10.30+, Python 3.13)
────────────────────────────────────────────────────────────────────────
FIRST-TIME SETUP (run once):
    pip install mediapipe opencv-python python-osc numpy

The new MediaPipe requires a separate model file. This script downloads it
automatically on first run (~29 MB, saved next to this script).
Model source: https://ai.google.dev/edge/mediapipe/solutions/vision/holistic_landmarker

RUN:
    python mocap_sender.py
    python mocap_sender.py --cam 1        # use a different camera index
    python mocap_sender.py --port 7401    # change OSC port

Press Q in the preview window to quit.
"""

import argparse
import os
import sys
import urllib.request
import threading
import time

import cv2
import numpy as np
from pythonosc import udp_client

import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision
from mediapipe.tasks.python.vision import HolisticLandmarker, HolisticLandmarkerOptions, RunningMode
from mediapipe.tasks.python.components.containers import NormalizedLandmark

# ── CLI ───────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser()
parser.add_argument("--cam",   type=int, default=0)
parser.add_argument("--host",  type=str, default="127.0.0.1")
parser.add_argument("--port",  type=int, default=7400)
parser.add_argument("--model", type=str, default="",
                    help="Path to holistic_landmarker.task (auto-downloaded if empty)")
args = parser.parse_args()

# ── Model download ────────────────────────────────────────────────────────────
MODEL_URL  = "https://storage.googleapis.com/mediapipe-models/holistic_landmarker/holistic_landmarker/float16/latest/holistic_landmarker.task"
MODEL_PATH = args.model or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "holistic_landmarker.task")

def download_model():
    if os.path.exists(MODEL_PATH):
        print(f"[mocap] Model found: {MODEL_PATH}")
        return
    print(f"[mocap] Downloading model (~29 MB) → {MODEL_PATH}")
    print("[mocap] (this only happens once)")
    try:
        def progress(count, block, total):
            pct = int(count * block * 100 / total)
            print(f"\r[mocap] Downloading... {pct}%", end="", flush=True)
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH, reporthook=progress)
        print("\n[mocap] Download complete.")
    except Exception as e:
        print(f"\n[ERROR] Download failed: {e}")
        print("  Please download manually from:")
        print(f"  {MODEL_URL}")
        print(f"  and place it at: {MODEL_PATH}")
        sys.exit(1)

download_model()

# ── OSC client ────────────────────────────────────────────────────────────────
client = udp_client.SimpleUDPClient(args.host, args.port)

# ── Shared result (written by callback, read by main thread) ──────────────────
_lock   = threading.Lock()
_result = None        # latest HolisticLandmarkerResult
_ts     = 0           # timestamp_ms of latest result

def _on_result(result, output_image, timestamp_ms):
    global _result, _ts
    with _lock:
        _result = result
        _ts     = timestamp_ms

# ── OSC senders ───────────────────────────────────────────────────────────────

def _send_lm(address, lm: NormalizedLandmark):
    # print(f"Sending data to {address}: {lm}")
    client.send_message(address, [float(lm.x), float(lm.y), float(lm.z)])

POSE_KEYS = [
    "nose",            # 0
    "left_eye_inner",  # 1
    "left_eye",        # 2
    "left_eye_outer",  # 3
    "right_eye_inner", # 4
    "right_eye",       # 5
    "right_eye_outer", # 6
    "left_ear",        # 7
    "right_ear",       # 8
    "mouth_left",      # 9
    "mouth_right",     # 10
    "left_shoulder",   # 11
    "right_shoulder",  # 12
    "left_elbow",      # 13
    "right_elbow",     # 14
    "left_wrist",      # 15
    "right_wrist",     # 16
    "left_pinky",      # 17
    "right_pinky",     # 18
    "left_index",      # 19
    "right_index",     # 20
    "left_thumb",      # 21
    "right_thumb",     # 22
    "left_hip",        # 23
    "right_hip",       # 24
    "left_knee",       # 25
    "right_knee",      # 26
    "left_ankle",      # 27
    "right_ankle",     # 28
    "left_heel",       # 29
    "right_heel",      # 30
    "left_foot_index", # 31
    "right_foot_index",# 32
]

# The Blender receiver uses these /pose/ addresses:
POSE_ADDRESS_MAP = {
    11: "/pose/left_shoulder",
    12: "/pose/right_shoulder",
    13: "/pose/left_elbow",
    14: "/pose/right_elbow",
    15: "/pose/left_wrist",
    16: "/pose/right_wrist",
    23: "/pose/left_hip",
    24: "/pose/right_hip",
    25: "/pose/left_knee",
    26: "/pose/right_knee",
    27: "/pose/left_ankle",
    28: "/pose/right_ankle",
    29: "/pose/left_ball",    # heel used as ball-of-foot proxy
    30: "/pose/right_ball",
    0:  "/pose/head",
}

# Computed landmarks (not directly from MediaPipe)
# hips midpoint = avg(23, 24); spine midpoint = avg(11,12,23,24)
def send_pose(pose_lms):
    if not pose_lms:
        return
    lm = pose_lms  # list of NormalizedLandmark

    # Send individual landmarks
    for idx, addr in POSE_ADDRESS_MAP.items():
        if idx < len(lm):
            _send_lm(addr, lm[idx])

    # Derived: hips centre
    if len(lm) > 24:
        hx = (lm[23].x + lm[24].x) / 2
        hy = (lm[23].y + lm[24].y) / 2
        hz = (lm[23].z + lm[24].z) / 2
        client.send_message("/pose/hips", [float(hx), float(hy), float(hz)])

    # Derived: spine (shoulder-mid used as upper spine point)
    if len(lm) > 12:
        sx = (lm[11].x + lm[12].x) / 2
        sy = (lm[11].y + lm[12].y) / 2
        sz = (lm[11].z + lm[12].z) / 2
        client.send_message("/pose/spine", [float(sx), float(sy), float(sz)])


FACE_KEY_INDICES = [1, 4, 10, 33, 61, 145, 152, 159, 263, 291, 300, 374, 386]

def send_face(face_lms):
    if not face_lms:
        return
    for i in FACE_KEY_INDICES:
        if i < len(face_lms):
            _send_lm(f"/face/{i}", face_lms[i])


def send_hand(hand_lms, side: str):
    if not hand_lms:
        return
    prefix = f"/hand/{side}/"
    for i, lm in enumerate(hand_lms):
        _send_lm(f"{prefix}{i}", lm)


# ── Drawing helpers (pure OpenCV — no mp.solutions needed) ───────────────────

HAND_CONNECTIONS = [
    (0,1),(1,2),(2,3),(3,4),       # thumb
    (0,5),(5,6),(6,7),(7,8),       # index
    (0,9),(9,10),(10,11),(11,12),  # middle
    (0,13),(13,14),(14,15),(15,16),# ring
    (0,17),(17,18),(18,19),(19,20),# pinky
    (5,9),(9,13),(13,17),          # palm
]

def draw_hand(frame, lms, color=(0, 220, 120)):
    if not lms:
        return
    h, w = frame.shape[:2]
    pts = [(int(lm.x * w), int(lm.y * h)) for lm in lms]
    for a, b in HAND_CONNECTIONS:
        cv2.line(frame, pts[a], pts[b], color, 1, cv2.LINE_AA)
    for pt in pts:
        cv2.circle(frame, pt, 3, color, -1, cv2.LINE_AA)

# Pose connections (subset — main body)
POSE_CONNECTIONS = [
    (11,12),(11,13),(13,15),(12,14),(14,16),  # arms
    (11,23),(12,24),(23,24),                  # torso
    (23,25),(25,27),(24,26),(26,28),          # legs
]

def draw_pose(frame, lms):
    if not lms:
        return
    h, w = frame.shape[:2]
    pts = {i: (int(lm.x * w), int(lm.y * h)) for i, lm in enumerate(lms)}
    for a, b in POSE_CONNECTIONS:
        if a in pts and b in pts:
            cv2.line(frame, pts[a], pts[b], (80, 160, 255), 2, cv2.LINE_AA)
    for pt in pts.values():
        cv2.circle(frame, pt, 4, (80, 160, 255), -1, cv2.LINE_AA)

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    base_opts = mp_python.BaseOptions(model_asset_path=MODEL_PATH)
    options   = HolisticLandmarkerOptions(
        base_options                  = base_opts,
        running_mode                  = RunningMode.LIVE_STREAM,
        min_face_detection_confidence = 0.5,
        min_face_landmarks_confidence = 0.5,
        min_pose_detection_confidence = 0.5,
        min_pose_landmarks_confidence = 0.5,
        min_hand_landmarks_confidence = 0.5,
        output_face_blendshapes       = False,
        result_callback               = _on_result,
    )

    cap = cv2.VideoCapture(args.cam)
    if not cap.isOpened():
        print(f"[ERROR] Could not open camera index {args.cam}")
        print("  Try: python mocap_sender.py --cam 1")
        sys.exit(1)

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    print(f"[mocap] Sending to {args.host}:{args.port}  |  Press Q to quit")

    with HolisticLandmarker.create_from_options(options) as landmarker:
        frame_idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                print("[ERROR] Camera read failed")
                break

            # MediaPipe expects RGB
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

            # Timestamp must be strictly increasing (ms)
            ts_ms = int(time.monotonic() * 1000)
            landmarker.detect_async(mp_image, ts_ms)
            frame_idx += 1

            # Read latest result
            with _lock:
                result = _result

            annotated = frame.copy()

            if result is not None:
                send_pose(result.pose_landmarks)
                send_face(result.face_landmarks)
                send_hand(result.left_hand_landmarks,  "left")
                send_hand(result.right_hand_landmarks, "right")

                draw_pose(annotated, result.pose_landmarks)
                draw_hand(annotated, result.left_hand_landmarks,  (0, 220, 120))
                draw_hand(annotated, result.right_hand_landmarks, (0, 180, 255))

                # Face dot
                if result.face_landmarks:
                    h, w = annotated.shape[:2]
                    for i in FACE_KEY_INDICES:
                        if i < len(result.face_landmarks):
                            lm = result.face_landmarks[i]
                            cv2.circle(annotated,
                                       (int(lm.x * w), int(lm.y * h)),
                                       2, (200, 100, 255), -1, cv2.LINE_AA)

            # HUD
            lm_count = 0
            if result:
                lm_count = (len(result.pose_landmarks or []) +
                            len(result.left_hand_landmarks or []) +
                            len(result.right_hand_landmarks or []))
            cv2.putText(annotated,
                        f"OSC → {args.host}:{args.port}   landmarks: {lm_count}",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 150), 2)
            cv2.imshow("MediaPipe Mocap Sender  [Q to quit]", annotated)

            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    cap.release()
    cv2.destroyAllWindows()
    print("[mocap] Done.")

if __name__ == "__main__":
    main()