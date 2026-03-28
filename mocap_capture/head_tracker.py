import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import socket
import json
import time
import numpy as np
import config

class HeadTracker:
    def __init__(self):
        self.latest_result = None
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.last_send_time = time.time()
        self.prev_rotation = np.zeros(3)
        
        def result_callback(result: vision.FaceLandmarkerResult, output_image: mp.Image, timestamp_ms: int):
            self.latest_result = result
            
        options = vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=config.HEAD_MODEL_PATH),
            running_mode=vision.RunningMode.LIVE_STREAM,
            num_faces=1,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            output_facial_transformation_matrixes=True,
            result_callback=result_callback
        )
        self.landmarker = vision.FaceLandmarker.create_from_options(options)

    def process(self, mp_image, timestamp_ms):
        self.landmarker.detect_async(mp_image, timestamp_ms)
        
    def draw_and_send(self, frame):
        res = self.latest_result
        if res and res.face_landmarks and res.facial_transformation_matrixes:
            matrix = res.facial_transformation_matrixes[0]

            rotation_matrix = matrix[:3, :3]
            tvec = matrix[:3, 3]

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

            current_rotation = np.array([pitch, yaw, roll])
            delta = np.abs(current_rotation - self.prev_rotation)
            delta = np.where(delta > 180, 360 - delta, delta)
            if np.max(delta) > 45:
                current_rotation = self.prev_rotation
            self.prev_rotation = current_rotation * 0.75 + current_rotation * 0.25

            x = float(tvec[0]) * 0.015
            y = float(tvec[1]) * -0.015
            z = float(tvec[2]) * -0.012

            head_data = {
                "head_position": [x, y, z],
                "head_rotation": [float(current_rotation[0]), float(current_rotation[1]), float(current_rotation[2])]
            }

            if time.time() - self.last_send_time > config.SEND_RATE:
                try:
                    self.sock.sendto(json.dumps(head_data).encode('utf-8'), (config.UDP_IP, config.HEAD_UDP_PORT))
                    self.last_send_time = time.time()
                except:
                    pass

            cv2.putText(frame, f"Head Yaw:{current_rotation[1]:6.1f} P:{current_rotation[0]:6.1f} R:{current_rotation[2]:6.1f}",
                        (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, f"Pos: [{x:.3f}, {y:.3f}, {z:.3f}]", (10, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 200, 0), 1)

    def close(self):
        self.landmarker.close()
        self.sock.close()
