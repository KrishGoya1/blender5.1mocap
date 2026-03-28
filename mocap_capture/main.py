import cv2
import mediapipe as mp
import sys
import config, utils
from hand_tracker import HandTracker
from head_tracker import HeadTracker
from torso_tracker import TorsoTracker

def run_capture(use_hands=True, use_head=True, use_torso=True):
    # Ensure models are downloaded
    if use_hands:
        utils.download_model(config.HAND_MODEL_URL, config.HAND_MODEL_PATH, "Hand Model")
    if use_head:
        utils.download_model(config.HEAD_MODEL_URL, config.HEAD_MODEL_PATH, "Face Model")
    if use_torso:
        utils.download_model(config.TORSO_MODEL_URL, config.TORSO_MODEL_PATH, "Torso Model")

    trackers = []
    if use_hands:
        trackers.append(HandTracker())
        print(f"👋 Hand Tracking Initialized (Port {config.HAND_UDP_PORT})")
    if use_head:
        trackers.append(HeadTracker())
        print(f"👤 Head Tracking Initialized (Port {config.HEAD_UDP_PORT})")
    if use_torso:
        trackers.append(TorsoTracker())
        print(f"👕 Torso Tracking Initialized (Port {config.TORSO_UDP_PORT})")

    if not trackers:
        print("No trackers selected. Exiting.")
        return

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    print("🎥 MoCap Started! Press 'q' to quit.")
    frame_timestamp = 0

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
            
        frame = cv2.flip(frame, 1) # Mirror

        # MediaPipe requires RGB
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        frame_timestamp += 33

        for tracker in trackers:
            tracker.process(mp_image, frame_timestamp)

        for tracker in trackers:
            tracker.draw_and_send(frame)

        cv2.imshow("MoCap Tracker - Press Q to Quit", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    for tracker in trackers:
        tracker.close()
    print("✅ MoCap Tracker stopped.")

if __name__ == "__main__":
    use_hands = True
    use_head = True
    use_torso = True
    
    if "--hands-only" in sys.argv:
        use_head = False
        use_torso = False
    elif "--head-only" in sys.argv:
        use_hands = False
        use_torso = False
    elif "--torso-only" in sys.argv:
        use_hands = False
        use_head = False
        
    run_capture(use_hands, use_head, use_torso)
