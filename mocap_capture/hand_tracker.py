import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import socket
import json
import time
import config

class HandTracker:
    def __init__(self):
        self.latest_result = None
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.last_send_time = time.time()
        
        def result_callback(result: vision.HandLandmarkerResult, output_image: mp.Image, timestamp_ms: int):
            self.latest_result = result
            
        options = vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=config.HAND_MODEL_PATH),
            running_mode=vision.RunningMode.LIVE_STREAM,
            num_hands=2,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            result_callback=result_callback
        )
        self.landmarker = vision.HandLandmarker.create_from_options(options)
        
        # Hand landmark connections for drawing
        self.CONNECTIONS = [
            (0,1), (1,2), (2,3), (3,4),
            (0,5), (5,6), (6,7), (7,8),
            (5,9), (9,10), (10,11), (11,12),
            (9,13), (13,14), (14,15), (15,16),
            (13,17), (0,17), (17,18), (18,19), (19,20)
        ]

    def process(self, mp_image, timestamp_ms):
        self.landmarker.detect_async(mp_image, timestamp_ms)
        
    def draw_and_send(self, frame):
        res = self.latest_result
        if res and res.hand_landmarks:
            hands_data = []
            for i in range(len(res.hand_landmarks)):
                hand_landmarks = res.hand_landmarks[i]
                handedness = res.handedness[i][0].category_name
                
                landmarks_data = []
                for lm in hand_landmarks:
                    landmarks_data.append([lm.x, lm.y, lm.z])
                    
                hands_data.append({
                    "handedness": handedness,
                    "landmarks": landmarks_data
                })

            if time.time() - self.last_send_time > config.SEND_RATE:
                try:
                    self.sock.sendto(json.dumps(hands_data).encode('utf-8'), (config.UDP_IP, config.HAND_UDP_PORT))
                    self.last_send_time = time.time()
                except:
                    pass
                    
            h, w, _ = frame.shape
            for i in range(len(res.hand_landmarks)):
                hand_landmarks = res.hand_landmarks[i]
                handedness = res.handedness[i][0].category_name
                px_coords = []
                for lm in hand_landmarks:
                    cx, cy = int(lm.x * w), int(lm.y * h)
                    px_coords.append((cx, cy))
                    cv2.circle(frame, (cx, cy), 5, (255, 0, 0), cv2.FILLED)
                    
                for connection in self.CONNECTIONS:
                    pt1 = px_coords[connection[0]]
                    pt2 = px_coords[connection[1]]
                    cv2.line(frame, pt1, pt2, (0, 255, 0), 2)

                y_pos = 30 + (i * 30)
                cv2.putText(frame, f"Hand: {handedness}", (10, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        else:
            cv2.putText(frame, "No Hand Detected", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

    def close(self):
        self.landmarker.close()
        self.sock.close()
