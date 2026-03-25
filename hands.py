# hands.py
# Real-time Hand Tracking using MediaPipe to Blender (UDP)

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import socket
import json
import time
import os
import urllib.request

# ====================== CONFIG ======================
UDP_IP = "127.0.0.1"
UDP_PORT = 5006
SEND_RATE = 1/60

# ====================== MODEL AUTO-DOWNLOAD ======================
MODEL_PATH = "hand_landmarker.task"
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"

if not os.path.exists(MODEL_PATH):
    print("📥 Downloading hand_landmarker.task (≈ 3.8 MB)...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    print("✅ Model ready!")

# ====================== MEDIA PIPE SETUP ======================
BaseOptions = mp.tasks.BaseOptions
HandLandmarker = mp.tasks.vision.HandLandmarker
HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

latest_result = None

def result_callback(result: vision.HandLandmarkerResult, output_image: mp.Image, timestamp_ms: int):
    global latest_result
    latest_result = result

options = HandLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=MODEL_PATH),
    running_mode=VisionRunningMode.LIVE_STREAM,
    num_hands=2,
    min_hand_detection_confidence=0.5,
    min_hand_presence_confidence=0.5,
    min_tracking_confidence=0.5,
    result_callback=result_callback
)

landmarker = HandLandmarker.create_from_options(options)

# UDP Socket
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# Webcam
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

print("🎥 Real-time Hand Tracking Started!")
print("   → Sending data to port 5006")
print("   Press 'q' to quit.")

last_send_time = time.time()
frame_timestamp = 0

# Hand landmark connections for drawing (0=Wrist, 1=Thumb_CMC, etc.)
HAND_CONNECTIONS = [
    (0,1), (1,2), (2,3), (3,4),          # Thumb
    (0,5), (5,6), (6,7), (7,8),          # Index
    (5,9), (9,10), (10,11), (11,12),     # Middle
    (9,13), (13,14), (14,15), (15,16),   # Ring
    (13,17), (0,17), (17,18), (18,19), (19,20) # Pinky & Palm
]

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break
        
    # Flip frame for mirror view
    frame = cv2.flip(frame, 1)

    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    frame_timestamp += 33
    landmarker.detect_async(mp_image, frame_timestamp)

    if latest_result and latest_result.hand_landmarks:
        hands_data = []
        for i in range(len(latest_result.hand_landmarks)):
            hand_landmarks = latest_result.hand_landmarks[i]
            handedness = latest_result.handedness[i][0].category_name  # "Left" or "Right"
            
            # Package the 21 landmarks into a structure Blender can use
            # Landmarks are normalized, we can use the x, y, z directly and scale them in Blender
            # Remember: Z is relative depth to the wrist here.
            landmarks_data = []
            for lm in hand_landmarks:
                landmarks_data.append([lm.x, lm.y, lm.z])
                
            hands_data.append({
                "handedness": handedness,
                "landmarks": landmarks_data
            })

        # Send data via UDP
        if time.time() - last_send_time > SEND_RATE:
            try:
                sock.sendto(json.dumps(hands_data).encode('utf-8'), (UDP_IP, UDP_PORT))
                last_send_time = time.time()
            except:
                pass
                
        # Draw on frame for visual debug natively with OpenCV
        h, w, _ = frame.shape
        
        for i in range(len(latest_result.hand_landmarks)):
            hand_landmarks = latest_result.hand_landmarks[i]
            handedness = latest_result.handedness[i][0].category_name
            # Convert landmarks to pixel coordinates
            px_coords = []
            for lm in hand_landmarks:
                cx, cy = int(lm.x * w), int(lm.y * h)
                px_coords.append((cx, cy))
                cv2.circle(frame, (cx, cy), 5, (255, 0, 0), cv2.FILLED)
                
            # Draw connections
            for connection in HAND_CONNECTIONS:
                pt1 = px_coords[connection[0]]
                pt2 = px_coords[connection[1]]
                cv2.line(frame, pt1, pt2, (0, 255, 0), 2)

            y_pos = 30 + (i * 30)
            cv2.putText(frame, f"Tracking: {handedness} Hand", (10, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    else:
        cv2.putText(frame, "No Hand Detected", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

    cv2.imshow("Hand Tracking - Press Q to Quit", frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Cleanup
cap.release()
cv2.destroyAllWindows()
landmarker.close()
sock.close()
print("✅ Hand tracking stopped.")
