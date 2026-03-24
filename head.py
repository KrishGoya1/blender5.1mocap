# head_tracker_mediapipe_tasks.py
# Real-time Head Tracking → Blender (MediaPipe Tasks API + OpenCV)
# FIXED: Auto-downloads the model if missing + clear error handling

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
    print("📥 Model 'face_landmarker.task' not found. Downloading (≈ 4.5 MB)...")
    try:
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
        print("✅ Model downloaded successfully!")
    except Exception as e:
        print(f"❌ Download failed: {e}")
        print("Please download manually from:")
        print(MODEL_URL)
        print("and place it in the same folder as this script.")
        exit(1)

# ====================== MEDIA PIPE TASK SETUP ======================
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
    result_callback=result_callback
)

landmarker = FaceLandmarker.create_from_options(options)

# UDP Socket
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# Webcam
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

print("🎥 Real-time Head Tracking System is LIVE!")
print("   → Your webcam is now tracking head position + rotation")
print("   → Data is streaming to Blender on UDP port 5005")
print("   Press 'q' to quit.")

last_send_time = time.time()
frame_timestamp = 0

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break

    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame)
    frame_timestamp += 33
    landmarker.detect_async(mp_image, frame_timestamp)

    if latest_result and latest_result.face_landmarks:
        face_landmarks = latest_result.face_landmarks[0]

        # Head pose estimation (same reliable method)
        landmark_indices = [1, 33, 263, 61, 291, 199]
        image_points = []
        object_points = []
        h, w = frame.shape[:2]

        for idx in landmark_indices:
            lm = face_landmarks[idx]
            image_points.append([lm.x * w, lm.y * h])
            object_points.append([lm.x * 10 - 5, lm.y * 10 - 5, lm.z * 10])

        image_points = np.array(image_points, dtype=np.float32)
        object_points = np.array(object_points, dtype=np.float32)

        focal_length = w
        center = (w / 2, h / 2)
        camera_matrix = np.array([[focal_length, 0, center[0]],
                                  [0, focal_length, center[1]],
                                  [0, 0, 1]], dtype=np.float32)
        dist_coeffs = np.zeros((4, 1))

        success, rvec, tvec = cv2.solvePnP(
            object_points, image_points, camera_matrix, dist_coeffs,
            flags=cv2.SOLVEPNP_ITERATIVE
        )

        if success:
            rotation_matrix, _ = cv2.Rodrigues(rvec)
            yaw   = np.degrees(np.arctan2(rotation_matrix[1, 0], rotation_matrix[0, 0]))
            pitch = np.degrees(np.arcsin(-rotation_matrix[2, 0]))
            roll  = np.degrees(np.arctan2(rotation_matrix[2, 1], rotation_matrix[2, 2]))

            x = float(tvec[0][0])
            y = float(tvec[1][0])
            z = float(tvec[2][0])

            head_data = {
                "head_position": [x * 0.01, -y * 0.01, -z * 0.01],
                "head_rotation": [pitch, yaw, roll]
            }

            if time.time() - last_send_time > SEND_RATE:
                try:
                    sock.sendto(json.dumps(head_data).encode('utf-8'), (UDP_IP, UDP_PORT))
                    print(head_data)
                    last_send_time = time.time()
                except Exception as e:
                    print(f"UDP send error: {e}")

            cv2.putText(frame, f"Yaw:{yaw:6.1f} Pitch:{pitch:6.1f} Roll:{roll:6.1f}",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

    cv2.imshow("Head Tracking System - Press Q to Quit", frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Cleanup
cap.release()
cv2.destroyAllWindows()
landmarker.close()
sock.close()
print("✅ Head tracking system stopped.")