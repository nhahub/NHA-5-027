"""Egypt ADAS - Full Camera Script

This script is derived from the original ADAS.ipynb notebook. It opens the default camera, runs YOLO object detection, MediaPipe face‑mesh and hand models, and evaluates driver state (Normal, Drowsy, Fatigued, Distracted).

Detected driver state is posted to the FastAPI server at `/adas/update` every 0.8 s so the LiveMap UI can react.
"""

import cv2
import time
import requests
import numpy as np
import mediapipe as mp
import math
import threading
import sys
from ultralytics import YOLO

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
API_URL = "http://127.0.0.1:8000/adas/update"
POST_INTERVAL = 0.8  # seconds

# ---------------------------------------------------------------------------
# Helper utilities (copied from the notebook)
# ---------------------------------------------------------------------------
LEFT_EYE = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33, 160, 158, 133, 153, 144]
MOUTH = [78, 308, 13, 14]


def euclidean_distance(p1, p2):
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def calculate_normalized_ear(eye_points, landmarks, img_w, img_h):
    pts = [(landmarks.landmark[i].x * img_w, landmarks.landmark[i].y * img_h) for i in eye_points]
    v1 = euclidean_distance(pts[1], pts[5])
    v2 = euclidean_distance(pts[2], pts[4])
    h = euclidean_distance(pts[0], pts[3])
    # face width is not used for the final ratio – kept for compatibility
    return (v1 + v2) / (2.0 * h) if h != 0 else 0.0


def calculate_normalized_mar(landmarks, img_w, img_h):
    pts = [(landmarks.landmark[i].x * img_w, landmarks.landmark[i].y * img_h) for i in MOUTH]
    v = euclidean_distance(pts[2], pts[3])
    h = euclidean_distance(pts[0], pts[1])
    return v / h if h != 0 else 0.0

# ---------------------------------------------------------------------------
# Initialise models
# ---------------------------------------------------------------------------
print("Initializing YOLO model …")
yolo_model = YOLO("yolov8n.pt")  # replace with your custom model if needed

mp_drawing = mp.solutions.drawing_utils
mp_face_mesh = mp.solutions.face_mesh
mp_hands = mp.solutions.hands

# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
def main():
    cap = cv2.VideoCapture(0)
    has_cam = cap.isOpened()
    if has_cam:
        print("✅ Camera opened successfully (Camera 0)")
    else:
        print("⚠️ No camera found – using synthetic frames for demo.")

    # Calibration placeholders (same as notebook)
    is_calibrated = False
    calib_start_time = time.time()
    calib_ears = []
    calib_mars = []
    BASE_EAR = 0.25
    BASE_MAR = 0.20

    # State tracking
    driver_state = "Normal"
    ear = 0.28
    mar = 0.15
    alert_msg = "السائق طبيعي"
    last_post = 0

    # MediaPipe contexts
    with mp_face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=True,
                              min_detection_confidence=0.5, min_tracking_confidence=0.5) as face_mesh,
         mp_hands.Hands(max_num_hands=2, min_detection_confidence=0.5,
                       min_tracking_confidence=0.5) as hands:

        while True:
            frame = None
            if has_cam:
                ret, frame = cap.read()
                if not ret:
                    frame = None
            if frame is None:
                # synthetic blank frame for environments without a webcam
                frame = np.zeros((400, 600, 3), dtype=np.uint8)

            # -------------------------------------------------------------------
            # YOLO object detection – we only use it to detect a phone (class 67)
            # -------------------------------------------------------------------
            phone_detected = False
            phone_boxes = []
            yolo_results = yolo_model(frame, verbose=False)
            for r in yolo_results:
                for box in r.boxes:
                    if int(box.cls[0]) == 67 and float(box.conf[0]) > 0.40:
                        phone_detected = True
                        x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
                        phone_boxes.append((x1, y1, x2, y2))
                        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
                        cv2.putText(frame, "CELL PHONE", (x1, y1 - 5),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)

            # -------------------------------------------------------------------
            # Hand detection – we use it to see if a hand is close to the phone
            # -------------------------------------------------------------------
            hand_using_phone = False
            hand_centers = []
            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            hand_results = hands.process(image_rgb)
            if hand_results.multi_hand_landmarks:
                for hand_landmarks in hand_results.multi_hand_landmarks:
                    mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)
                    hx = int(hand_landmarks.landmark[9].x * frame.shape[1])
                    hy = int(hand_landmarks.landmark[9].y * frame.shape[0])
                    hand_centers.append((hx, hy))
            for (px1, py1, px2, py2) in phone_boxes:
                for (hx, hy) in hand_centers:
                    if px1 - 50 <= hx <= px2 + 50 and py1 - 50 <= hy <= py2 + 50:
                        hand_using_phone = True
                        break

            # -------------------------------------------------------------------
            # Face mesh – compute EAR, MAR and head yaw for fatigue detection
            # -------------------------------------------------------------------
            face_results = face_mesh.process(image_rgb)
            is_drowsy = False
            is_fainting = False
            is_yawning = False
            is_stressed = False
            is_distracted = False

            if face_results.multi_face_landmarks:
                for face_landmarks in face_results.multi_face_landmarks:
                    h, w, _ = frame.shape
                    # EAR / MAR
                    left_ear = calculate_normalized_ear(LEFT_EYE, face_landmarks, w, h)
                    right_ear = calculate_normalized_ear(RIGHT_EYE, face_landmarks, w, h)
                    avg_ear = (left_ear + right_ear) / 2.0
                    cur_mar = calculate_normalized_mar(face_landmarks, w, h)

                    # Calibration (first few seconds)
                    if not is_calibrated:
                        calib_ears.append(avg_ear)
                        calib_mars.append(cur_mar)
                        if time.time() - calib_start_time > 4.0:
                            BASE_EAR = np.median(calib_ears)
                            BASE_MAR = np.median(calib_mars)
                            is_calibrated = True
                        cv2.putText(frame, "CALIBRATING... LOOK FORWARD", (20, 50),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                        continue

                    # Drowsiness based on EAR
                    ear_threshold = BASE_EAR * 0.58
                    if avg_ear < ear_threshold:
                        # simple timing – reuse the notebook logic (1s drowsy, 3s faint)
                        if 'eye_closed_start' not in locals():
                            eye_closed_start = time.time()
                        closed_dur = time.time() - eye_closed_start
                        if closed_dur >= 3.0:
                            is_fainting = True
                        elif closed_dur >= 1.0:
                            is_drowsy = True
                    else:
                        eye_closed_start = time.time()

                    # Yawning detection
                    if cur_mar > (BASE_MAR * 2.2):
                        if 'yawn_start' not in locals():
                            yawn_start = time.time()
                        if time.time() - yawn_start >= 1.2:
                            is_yawning = True
                    else:
                        yawn_start = time.time()

                    # Simple head‑yaw distraction detection
                    # SolvePnP to obtain yaw (copied from notebook)
                    face_3d, face_2d = [], []
                    for idx in [33, 263, 1, 61, 291, 199]:
                        lm = face_landmarks.landmark[idx]
                        x, y = int(lm.x * w), int(lm.y * h)
                        face_2d.append([x, y])
                        face_3d.append([x, y, lm.z])
                    face_2d = np.array(face_2d, dtype=np.float64)
                    face_3d = np.array(face_3d, dtype=np.float64)
                    cam_matrix = np.array([[w, 0, w / 2], [0, w, h / 2], [0, 0, 1]], dtype=np.float64)
                    dist_matrix = np.zeros((4, 1), dtype=np.float64)
                    _, rot_vec, _ = cv2.solvePnP(face_3d, face_2d, cam_matrix, dist_matrix)
                    rmat, _ = cv2.Rodrigues(rot_vec)
                    angles, _, _, _, _, _ = cv2.RQDecomp3x3(rmat)
                    yaw = angles[1] * 360
                    if abs(yaw) > 10:
                        is_distracted = True

            # -------------------------------------------------------------------
            # Determine driver state and corresponding telemetry values
            # -------------------------------------------------------------------
            if is_fainting:
                driver_state = "Drowsy"
                ear = 0.12
                alert_msg = "🚨 نوبة غفوة!"
            elif is_drowsy:
                driver_state = "Drowsy"
                ear = 0.16
                alert_msg = "🚨 رصد نعاس!"
            elif is_yawning:
                driver_state = "Fatigued"
                mar = 0.45
                alert_msg = "🥱 رصد تثاؤب متكرر!"
            elif hand_using_phone or phone_detected:
                driver_state = "Distracted"
                alert_msg = "📱 تشتت بسبب الهاتف!"
            else:
                driver_state = "Normal"
                ear = 0.28
                mar = 0.15
                alert_msg = "✅ السائق طبيعي"

            # -------------------------------------------------------------------
            # Visual overlay for debugging
            # -------------------------------------------------------------------
            cv2.putText(frame, f"ADAS State: {driver_state}", (20, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0) if driver_state == "Normal" else (0, 0, 255), 2)
            cv2.putText(frame, f"EAR: {ear:.2f}  MAR: {mar:.2f}", (20, 65),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.putText(frame, f"{alert_msg}", (20, 100),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

            # -------------------------------------------------------------------
            # Post telemetry to the backend at a fixed interval
            # -------------------------------------------------------------------
            now = time.time()
            if now - last_post >= POST_INTERVAL:
                last_post = now
                try:
                    requests.post(API_URL, json={
                        "driver_state": driver_state,
                        "ear": float(ear),
                        "mar": float(mar),
                        "phone_detected": driver_state == "Distracted",
                        "alert_message": alert_msg
                    }, timeout=1.0)
                except Exception:
                    # non‑critical – backend may be restarting
                    pass

            # Show frame (optional – useful for local debugging)
            cv2.imshow('Egypt ADAS - Full System', frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break

    # Cleanup
    if has_cam:
        cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
