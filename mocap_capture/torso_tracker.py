import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import socket
import json
import time
import config

class TorsoTracker:
    def __init__(self):
        self.latest_result = None
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.last_send_time = time.time()
        
        def result_callback(result: vision.PoseLandmarkerResult, output_image: mp.Image, timestamp_ms: int):
            self.latest_result = result
            
        options = vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=config.TORSO_MODEL_PATH),
            running_mode=vision.RunningMode.LIVE_STREAM,
            num_poses=1,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            result_callback=result_callback
        )
        self.landmarker = vision.PoseLandmarker.create_from_options(options)

    def process(self, mp_image, timestamp_ms):
        self.landmarker.detect_async(mp_image, timestamp_ms)
        
    def draw_and_send(self, frame):
        res = self.latest_result
        if res and res.pose_landmarks:
            landmarks_data = []
            
            # MediaPipe Pose has 33 landmarks
            for lm in res.pose_landmarks[0]:
                landmarks_data.append([lm.x, lm.y, lm.z])
                
            torso_data = {
                "pose_landmarks": landmarks_data
            }

            if time.time() - self.last_send_time > config.SEND_RATE:
                try:
                    self.sock.sendto(json.dumps(torso_data).encode('utf-8'), (config.UDP_IP, config.TORSO_UDP_PORT))
                    self.last_send_time = time.time()
                except:
                    pass
                    
            h, w, _ = frame.shape
            
            # Let's draw the lines connecting shoulders (11, 12) and hips (23, 24)
            torso_connections = [(11, 12), (11, 23), (12, 24), (23, 24)]
            px_coords = {}
            for idx in [11, 12, 23, 24]:
                lm = res.pose_landmarks[0][idx]
                cx, cy = int(lm.x * w), int(lm.y * h)
                px_coords[idx] = (cx, cy)
                cv2.circle(frame, (cx, cy), 5, (0, 0, 255), cv2.FILLED)
                
            for pt1, pt2 in torso_connections:
                cv2.line(frame, px_coords[pt1], px_coords[pt2], (255, 0, 0), 2)

            cv2.putText(frame, f"Torso Detected", (10, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        else:
            cv2.putText(frame, "No Torso Detected", (10, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 128), 2)

    def close(self):
        self.landmarker.close()
        self.sock.close()
