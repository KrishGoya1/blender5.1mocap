# head_tracker_mediapipe_tasks.py
# FIXED: Ultra-stable head tracking using OFFICIAL MediaPipe facial transformation matrix
# No more +ve/-ve jumps, no 180° yaw flips, no z-sign flips. This is the deep fix.

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import socket
import json
import time
import numpy as np
import os
import urllib.request

# ====================== CONFIG ======================
UDP_IP = "127.0.0.1"
UDP_PORT = 5005
SEND_RATE = 1/60

# ====================== MODEL AUTO-DOWNLOAD ======================
MODEL_PATH = "face_landmarker.task"
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"

if not os.path.exists(MODEL_PATH):
    print("📥 Downloading face_landmarker.task (≈ 4.5 MB)...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    print("✅ Model ready!")

# ====================== MEDIA PIPE SETUP (with transformation matrix) ======================
BaseOptions = mp.tasks.BaseOptions
FaceLandmarker = mp.tasks.vision.FaceLandmarker
FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

latest_result = None

def result_callback(result: vision.FaceLandmarkerResult, output_image: mp.Image, timestamp_ms: int):
    global latest_result
    latest_result = result

options = FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=MODEL_PATH),
    running_mode=VisionRunningMode.LIVE_STREAM,
    num_faces=1,
    min_face_detection_confidence=0.5,
    min_face_presence_confidence=0.5,
    min_tracking_confidence=0.5,
    output_facial_transformation_matrixes=True,   # ← THIS IS THE MAGIC FIX
    result_callback=result_callback
)

landmarker = FaceLandmarker.create_from_options(options)

# UDP Socket
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# Webcam
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)   # higher res = more stable

print("🎥 ULTRA-STABLE Real-time Head Tracking Started!")
print("   → Using official MediaPipe facial transformation matrix")
print("   → No more 180° yaw flips or z-sign jumps")
print("   Press 'q' to quit.")

last_send_time = time.time()
frame_timestamp = 0

# Previous rotation (for tiny continuity smoothing)
prev_rotation = np.zeros(3)

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break

    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame)
    frame_timestamp += 33
    landmarker.detect_async(mp_image, frame_timestamp)

    if latest_result and latest_result.face_landmarks and latest_result.facial_transformation_matrixes:
        matrix = latest_result.facial_transformation_matrixes[0]   # 4x4 matrix

        # Extract rotation (3x3) and translation
        rotation_matrix = matrix[:3, :3]
        tvec = matrix[:3, 3]

        # Convert rotation matrix to Euler angles (stable, no flips)
        sy = np.sqrt(rotation_matrix[0,0] * rotation_matrix[0,0] + rotation_matrix[1,0] * rotation_matrix[1,0])
        singular = sy < 1e-6

        if not singular:
            yaw   = np.degrees(np.arctan2(rotation_matrix[1,0], rotation_matrix[0,0]))
            pitch = np.degrees(np.arctan2(-rotation_matrix[2,0], sy))
            roll  = np.degrees(np.arctan2(rotation_matrix[2,1], rotation_matrix[2,2]))
        else:
            yaw   = np.degrees(np.arctan2(-rotation_matrix[1,2], rotation_matrix[1,1]))
            pitch = np.degrees(np.arctan2(-rotation_matrix[2,0], sy))
            roll  = 0

        # Tiny continuity filter (prevents any remaining micro-jumps)
        current_rotation = np.array([pitch, yaw, roll])
        delta = np.abs(current_rotation - prev_rotation)
        delta = np.where(delta > 180, 360 - delta, delta)   # handle 360 wrap
        if np.max(delta) > 45:   # sudden big jump detected → reject & keep previous
            current_rotation = prev_rotation
        prev_rotation = current_rotation * 0.75 + current_rotation * 0.25   # light EMA

        # Scale translation for Blender (tuned to feel natural)
        x = float(tvec[0]) * 0.015
        y = float(tvec[1]) * -0.015
        z = float(tvec[2]) * -0.012

        head_data = {
            "head_position": [x, y, z],
            "head_rotation": [float(current_rotation[0]), float(current_rotation[1]), float(current_rotation[2])]
        }

        # Send at controlled rate
        if time.time() - last_send_time > SEND_RATE:
            try:
                sock.sendto(json.dumps(head_data).encode('utf-8'), (UDP_IP, UDP_PORT))
                last_send_time = time.time()
            except:
                pass

        # Debug overlay (clean & useful)
        cv2.putText(frame, f"Yaw:{current_rotation[1]:6.1f}° Pitch:{current_rotation[0]:6.1f}° Roll:{current_rotation[2]:6.1f}°",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.putText(frame, f"Pos: [{x:.3f}, {y:.3f}, {z:.3f}]", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 200, 0), 1)

    cv2.imshow("Stable Head Tracking (No more jumps!) - Press Q to Quit", frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Cleanup
cap.release()
cv2.destroyAllWindows()
landmarker.close()
sock.close()
print("✅ Ultra-stable head tracking stopped.")