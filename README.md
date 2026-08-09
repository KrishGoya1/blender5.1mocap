<img width="100%" alt="Figma Project Export" src="https://github.com/user-attachments/assets/29533abc-ad21-43ae-931e-8ee27f3e1089" />

# Blender Realtime MoCap

> **Live webcam → Blender motion capture.** Stream hand, head, and torso tracking data from your webcam directly into Blender in realtime using MediaPipe and UDP sockets.

---

## Overview

This project is a two-part system that bridges **Google MediaPipe** landmark detection with **Blender's** armature system over local UDP sockets. Pose data is captured from a standard webcam, sent at up to 60Hz, and applied to procedurally built armatures inside Blender with configurable smoothing.

```
Webcam
  └─▶ MediaPipe (Python) ──UDP──▶ Blender Add-on ──▶ Armature Bones
         ├── Face Landmarker    port 5005    HeadTracker
         ├── Hand Landmarker    port 5006    HandTracker_Left / Right
         └── Pose Landmarker    port 5007    TorsoTracker
```

### Tracked Body Parts

| Tracker   | MediaPipe Model         | Landmarks                           | Blender Object                          | UDP Port |
| --------- | ----------------------- | ----------------------------------- | --------------------------------------- | -------- |
| **Head**  | Face Landmarker         | 478 facial points → 6-DoF head pose | `HeadTracker`                           | 5005     |
| **Hands** | Hand Landmarker         | 21 landmarks × 2 hands              | `HandTracker_Left`, `HandTracker_Right` | 5006     |
| **Torso** | Pose Landmarker (Heavy) | 33 body landmarks → 4 key joints    | `TorsoTracker`                          | 5007     |

---

---

## Requirements

### Python (Capture Script)

- **Python 3.10+**
- **OpenCV** : webcam capture and viewport drawing
- **MediaPipe** : landmark detection models

```bash
pip install opencv-python mediapipe
```

> **Note:** MediaPipe requires `numpy`. It will be installed automatically as a dependency.

### Blender (Add-on)

- **Blender 4.0 or later**
- No additional Python packages needed Blender ships with its own Python environment.

---

## 🚀 Quick Start

The system has **two independent parts** that run simultaneously. Start **Blender first**, then the capture script.

### Step 1 Install the Blender Add-on

1. Open Blender (with `rigged-model.blend` or any scene)
2. Navigate to `Edit → Preferences → Add-ons → Install…`
3. Select **`mocap_addon.zip`** from the project root
4. Tick the checkbox next to **"Real-time MoCap (Webcam → Blender)"** to enable it

### Step 2 Start Tracking in Blender

1. In the **3D Viewport**, press `N` to open the sidebar
2. Click the **"MoCap Tracker"** tab
3. Click **▶ Start** for any or all trackers (Hand / Head / Torso)
   - Each tracker opens its UDP socket and begins listening immediately
   - Blender objects (`HandTracker_Left`, `HandTracker_Right`, `HeadTracker`, `TorsoTracker`) are **automatically created** if they don't exist

### Step 3 Run the Python Capture Script

Open a terminal and run:

```bash
cd PATH\Blender-MoCap\mocap_capture
python main.py
```

(change the path to your installation path)

A webcam window will open showing the live skeleton overlay. Press **`Q`** to quit.

> **Common mistake:** `main.py` lives inside `mocap_capture/`, not the project root. Running `python main.py` from the root directory will fail.

---

## CLI Options

You can run individual trackers in isolation using flags:

```bash
python main.py                  # All three trackers (default)
python main.py --hands-only     # Hand tracking only  (port 5006)
python main.py --head-only      # Head tracking only  (port 5005)
python main.py --torso-only     # Torso tracking only (port 5007)
```

---

## Configuration

All tunable parameters live in `mocap_capture/config.py`:

```python
UDP_IP        = "127.0.0.1"   # Target host (localhost by default)
HAND_UDP_PORT = 5006
HEAD_UDP_PORT = 5005
TORSO_UDP_PORT = 5007

SEND_RATE = 1 / 60            # Max transmission rate (~60 Hz)

# MediaPipe .task model paths (auto-downloaded if missing)
HAND_MODEL_PATH  = "hand_landmarker.task"
HEAD_MODEL_PATH  = "face_landmarker.task"
TORSO_MODEL_PATH = "pose_landmarker_heavy.task"
```

### Smoothing

Each tracker exposes an independent **Smoothing Factor** slider in the Blender N-panel (`0.0` → `1.0`):

| Value  | Effect                                            |
| ------ | ------------------------------------------------- |
| `0.0`  | Raw, unfiltered landmark positions (jittery)      |
| `0.68` | **Default** balanced responsiveness and stability |
| `1.0`  | Maximum smoothing (slow to respond, very stable)  |

Smoothing is applied via exponential weighted averaging each frame inside the modal operator.

---

## How It Works

### Capture Side (`mocap_capture/`)

1. **`main.py`** opens the webcam at 1280×720, mirrors the frame, and dispatches each frame to all active trackers.
2. Each tracker uses MediaPipe's **LIVE_STREAM** running mode detection runs asynchronously via a callback, so it never blocks the camera loop.
3. Results are serialised to **JSON** and sent over UDP at a capped rate (`SEND_RATE`).

**Head tracker specifics:** Extracts a 4×4 facial transformation matrix from MediaPipe, decomposes it into Euler angles (yaw/pitch/roll) and a translation vector, and applies a jitter filter that rejects any rotation delta > 45° per frame.

**Hand tracker specifics:** Sends a JSON array of up to 2 hands, each containing `handedness` (`"Left"` / `"Right"`) and a list of 21 `[x, y, z]` normalised landmark coordinates.

**Torso tracker specifics:** Sends all 33 pose landmarks, but the Blender add-on currently uses only the 4 key joints left/right shoulders (indices 11, 12) and left/right hips (indices 23, 24).

### Blender Side (`mocap_addon/`)

1. **`rig_builder.py`** procedurally creates armatures on first start:
   - **Hands:** 21 invisible `_root` tracking bones + connected visual bones with `COPY_LOCATION` + `STRETCH_TO` constraints
   - **Head:** A single `HEAD` bone, a UV sphere mesh (head), and a green cone (nose, front indicator), all parented to the armature
   - **Torso:** 4 `_root` bones for the key joints + 4 connecting visual bones with the same constraint approach
2. **`operators.py`** runs a **modal operator** per tracker. A Blender event timer fires every 10ms, reads UDP data non-blockingly, and updates pose bone locations/rotations in-place.
3. **`properties.py`** registers per-scene `FloatProperty` smoothing sliders, stored in the `.blend` file.

---

## UDP Packet Format

### Head (`port 5005`)

```json
{
  "head_position": [x, y, z],
  "head_rotation": [pitch_deg, yaw_deg, roll_deg]
}
```

### Hands (`port 5006`)

```json
[
  {
    "handedness": "Left",
    "landmarks": [[x0,y0,z0], [x1,y1,z1], ..., [x20,y20,z20]]
  },
  {
    "handedness": "Right",
    "landmarks": [[x0,y0,z0], ..., [x20,y20,z20]]
  }
]
```

### Torso (`port 5007`)

```json
{
  "pose_landmarks": [[x0,y0,z0], [x1,y1,z1], ..., [x32,y32,z32]]
}
```

All coordinates are MediaPipe normalised values (`[0, 1]` range for x/y, depth-relative for z). The Blender operator remaps them to world-space units with a `SCALE = 1.0` factor.

---

## Troubleshooting

| Problem                                 | Cause                                      | Fix                                                                     |
| --------------------------------------- | ------------------------------------------ | ----------------------------------------------------------------------- |
| `No such file or directory: main.py`    | Running from project root                  | `cd mocap_capture` first                                                |
| `Socket error: [WinError 10048]`        | Port already bound (Blender crash/restart) | Click **⏹ Stop** then **▶ Start** again in the N-panel                  |
| `No Hand/Head Detected` shown in webcam | Poor lighting or out of frame              | Improve lighting; stay within ~1m of camera                             |
| Model file missing at startup           | First run without pre-downloaded models    | Script auto-downloads from Google Storage (requires internet)           |
| Hand bones not updating                 | Wrong armature name in scene               | Delete `HandTracker_Left`/`Right` objects; click Start again to rebuild |
| Jittery motion                          | Smoothing too low                          | Increase the Smoothing slider toward `1.0` in the N-panel               |

---

## Extending the Project

- **Add more torso joints:** The Pose Landmarker provides 33 landmarks (full body). Extend the `mapping` dict in `operators.py` and add corresponding bones in `rig_builder.py`.
- **Network streaming:** Change `UDP_IP` in `config.py` to a remote machine's IP address to capture and render on different computers.
- **Keyframe baking:** Add an operator that samples the live bone positions and inserts keyframes for offline animation.
- **Finger bone rotations:** Currently hands use landmark _positions_. Finger rotations can be computed from adjacent landmark vectors for a more realistic rig.

---

FEEL FREE TO CONTACT ME AT MY EMAIL `goyalkrish183@gmail.com` FOR FEATURE REQUESTS, SUPPORT OR IMPROVEMENT SUGGESTIONS :D
