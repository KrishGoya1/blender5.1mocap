import sys
import os
import urllib.request
import threading
import numpy as np
from mathutils import Vector, Matrix

import site as _site
_user_site = _site.getusersitepackages()
if isinstance(_user_site, str) and _user_site not in sys.path:
    sys.path.insert(0, _user_site)

# ─────────────────────────────────────────────
#  Global state
# ─────────────────────────────────────────────
_lock      = threading.Lock()
_raw       = None       # np.ndarray (33, 4)
_smoothed  = None
_thread    = None
_running   = False
_status    = "Idle"

# ─────────────────────────────────────────────
#  Dependency helper
# ─────────────────────────────────────────────
_deps_cache = None

def deps_ok(force_recheck=False):
    global _deps_cache
    if _deps_cache is not None and not force_recheck:
        return _deps_cache
    try:
        import cv2                        # noqa
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        _deps_cache = True
    except Exception as e:
        print(f"XBot MoCap Dependency Error: {e}")
        _deps_cache = False
    return _deps_cache

# ─────────────────────────────────────────────
#  Model downloader helper
# ─────────────────────────────────────────────
def _ensure_model():
    here = os.path.dirname(os.path.abspath(__file__))
    model_path = os.path.join(here, "pose_landmarker_full.task")
    if not os.path.exists(model_path):
        url = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task"
        with _lock:
            global _status
            _status = "Downloading Pose Model (8MB)..."
        try:
            print("Downloading MediaPipe Pose Landmarker model...")
            urllib.request.urlretrieve(url, model_path)
            print("Model downloaded successfully.")
        except Exception as e:
            with _lock:
                _status = f"ERROR Model Download: {e}"
            return None
    return model_path

# ─────────────────────────────────────────────
#  Background capture thread
# ─────────────────────────────────────────────
def _capture_loop(camera_idx: int):
    global _raw, _status, _running

    try:
        import cv2
        import numpy as np
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
    except Exception as e:
        with _lock:
            _status = f"ERROR import: {e}"
        return

    model_path = _ensure_model()
    if not model_path:
        return

    with _lock:
        _status = "Opening camera…"

    dshow = getattr(cv2, 'CAP_DSHOW', None)
    cap = None
    for backend in ([dshow, cv2.CAP_ANY] if dshow is not None else [cv2.CAP_ANY]):
        cap = cv2.VideoCapture(camera_idx, backend)
        if cap.isOpened():
            break
        cap.release()
        cap = None

    if cap is None or not cap.isOpened():
        with _lock:
            _status = f"ERROR: Cannot open camera {camera_idx}"
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    with _lock:
        _status = "Initialising MediaPipe Tasks API…"
        
    try:
        base_options = python.BaseOptions(model_asset_path=model_path)
        options = vision.PoseLandmarkerOptions(
            base_options=base_options,
            output_segmentation_masks=False,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        detector = vision.PoseLandmarker.create_from_options(options)
    except Exception as e:
        with _lock:
            _status = f"ERROR MediaPipe: {e}"
        cap.release()
        return

    with _lock:
        _status = "Running ✓"
    try:
        while _running:
            ret, frame = cap.read()
            if not ret:
                continue
            
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            
            # Using synchronous detection for simplicity in our own async background thread
            detection_result = detector.detect(mp_image)
            
            if detection_result.pose_world_landmarks:
                # We only process the first person found
                lms = detection_result.pose_world_landmarks[0]
                arr = np.array(
                    [[lm.x, lm.y, lm.z, lm.visibility] for lm in lms],
                    dtype=np.float32,
                )
                with _lock:
                    _raw = arr
    except Exception as e:
        with _lock:
            _status = f"ERROR loop: {e}"
    finally:
        cap.release()
        detector.close()
        with _lock:
            if _status.startswith("Running"):
                _status = "Stopped"

# ─────────────────────────────────────────────
#  Coordinate & Bone helpers
# ─────────────────────────────────────────────
def lm_to_vec(raw, idx):
    x, y, z = float(raw[idx, 0]), float(raw[idx, 1]), float(raw[idx, 2])
    return Vector((-x, -z, y))

def direction(raw, root_idx, tip_idx):
    v = lm_to_vec(raw, tip_idx) - lm_to_vec(raw, root_idx)
    return v.normalized() if v.length > 1e-6 else None

def align_bone(arm_obj, pose_bone, direction_world):
    arm_rot_inv = arm_obj.matrix_world.to_3x3().inverted()
    target_y = (arm_rot_inv @ direction_world).normalized()

    cur = pose_bone.matrix.copy()
    loc = cur.col[3].xyz.copy()
    old_x = cur.to_3x3().col[0].normalized()

    x_proj = old_x - old_x.dot(target_y) * target_y
    if x_proj.length < 1e-6:
        fallback = Vector((0, 0, 1)) if abs(target_y.y) < 0.9 else Vector((1, 0, 0))
        x_proj = fallback - fallback.dot(target_y) * target_y
    x_new = x_proj.normalized()
    z_new = x_new.cross(target_y).normalized()

    m = Matrix((
        (x_new.x, target_y.x, z_new.x, loc.x),
        (x_new.y, target_y.y, z_new.y, loc.y),
        (x_new.z, target_y.z, z_new.z, loc.z),
        (0,        0,          0,        1   ),
    ))
    pose_bone.matrix = m
