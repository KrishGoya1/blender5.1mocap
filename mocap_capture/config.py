# config.py
UDP_IP = "127.0.0.1"
HAND_UDP_PORT = 5006
HEAD_UDP_PORT = 5005
SEND_RATE = 1/60

HAND_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
HAND_MODEL_PATH = "hand_landmarker.task"

HEAD_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"
HEAD_MODEL_PATH = "face_landmarker.task"

TORSO_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task"
TORSO_MODEL_PATH = "pose_landmarker_heavy.task"
TORSO_UDP_PORT = 5007
