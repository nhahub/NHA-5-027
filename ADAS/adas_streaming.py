"""Egypt ADAS - Streaming Camera Script (MediaPipe Tasks v1.1+)

Derived from ADAS.ipynb. Opens the camera, runs:
- FaceLandmarker (Face Mesh + EAR drowsiness/fainting + MAR yawning + Head Yaw distraction)
- HandLandmarker (Hand tracking + phone usage + hand-on-head stress)
- ObjectDetector (Cell phone detection)
Exposes annotated BGR frames as JPEG bytes for FastAPI MJPEG streaming and
live driver telemetry (Normal / Drowsy / Fatigued / Distracted).
"""

import math
import os
import threading
import time

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_MODELS_DIR = os.path.join(_SCRIPT_DIR, "models")

FACE_MODEL_PATH = os.path.join(_MODELS_DIR, "face_landmarker.task")
HAND_MODEL_PATH = os.path.join(_MODELS_DIR, "hand_landmarker.task")
_LITE2_PATH = os.path.join(_MODELS_DIR, "efficientdet_lite2.tflite")
_LITE0_PATH = os.path.join(_MODELS_DIR, "efficientdet_lite0.tflite")
OBJECT_MODEL_PATH = _LITE2_PATH if os.path.exists(_LITE2_PATH) else _LITE0_PATH

# Landmark indices matching ADAS.ipynb
LEFT_EYE = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33, 160, 158, 133, 153, 144]
MOUTH = [78, 308, 13, 14]
HEAD_POSE_INDICES = [33, 263, 1, 61, 291, 199]


def euclidean_distance(p1, p2):
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def calculate_normalized_ear(eye_points, landmarks, img_w, img_h):
    pts = [(landmarks[i].x * img_w, landmarks[i].y * img_h) for i in eye_points]
    v1 = euclidean_distance(pts[1], pts[5])
    v2 = euclidean_distance(pts[2], pts[4])
    h = euclidean_distance(pts[0], pts[3])
    return (v1 + v2) / (2.0 * h) if h != 0 else 0.0


def calculate_normalized_mar(landmarks, img_w, img_h):
    pts = [(landmarks[i].x * img_w, landmarks[i].y * img_h) for i in MOUTH]
    v = euclidean_distance(pts[2], pts[3])
    h = euclidean_distance(pts[0], pts[1])
    return v / h if h != 0 else 0.0


# ---------------------------------------------------------------------------
# Shared state read by ModelAPI/app.py
# ---------------------------------------------------------------------------
_lock = threading.Lock()
_latest_frame = None
_latest_jpeg = None
_running = False
_thread = None
_camera_error = None

driver_state = "Normal"
driver_ear = 0.28
driver_mar = 0.15
phone_detected = False
driver_alert = "✅ السائق في حالة انتباه طبيعية"
driver_alert_key = ""
buzzer_level = 0


def get_telemetry():
    """Return a snapshot dict of the current ADAS telemetry."""
    with _lock:
        return {
            "driver_state": driver_state,
            "ear": driver_ear,
            "mar": driver_mar,
            "phone_detected": phone_detected,
            "alert_message": driver_alert,
            "alert_key": driver_alert_key,
            "buzzer_level": buzzer_level,
            "is_active": _running,
        }


def get_latest_jpeg():
    """Return the latest pre-encoded JPEG bytes without blocking the capture loop."""
    with _lock:
        return _latest_jpeg


def is_running():
    return _running


def get_camera_error():
    return _camera_error


def start():
    """Start the ADAS capture loop in a background thread."""
    global _running, _thread, _camera_error
    if _running:
        return True
    _camera_error = None
    _running = True
    _thread = threading.Thread(target=_capture_loop, daemon=True)
    _thread.start()
    # Wait briefly for camera initialization or early failure
    deadline = time.time() + 3.0
    while time.time() < deadline:
        if _latest_frame is not None or not _running:
            break
        time.sleep(0.05)
    return _running


def stop():
    """Stop the ADAS capture loop and release resources."""
    global _running, _latest_frame, driver_state, driver_ear, driver_mar, phone_detected, driver_alert, driver_alert_key, buzzer_level
    _running = False
    if _thread is not None:
        _thread.join(timeout=5)
    with _lock:
        _latest_frame = None
        driver_state = "Normal"
        driver_ear = 0.28
        driver_mar = 0.15
        phone_detected = False
        driver_alert = "السائق في حالة انتباه طبيعية"
        driver_alert_key = ""
        buzzer_level = 0
    print("🛑 ADAS streaming stopped")


def _create_detectors():
    face_landmarker = vision.FaceLandmarker.create_from_options(
        vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=FACE_MODEL_PATH),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=1,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
    )
    hand_landmarker = vision.HandLandmarker.create_from_options(
        vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=HAND_MODEL_PATH),
            running_mode=vision.RunningMode.IMAGE,
            num_hands=2,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
    )
    object_detector = None
    if os.path.exists(OBJECT_MODEL_PATH):
        object_detector = vision.ObjectDetector.create_from_options(
            vision.ObjectDetectorOptions(
                base_options=mp_python.BaseOptions(model_asset_path=OBJECT_MODEL_PATH),
                running_mode=vision.RunningMode.IMAGE,
                score_threshold=0.22,
            )
        )
    return face_landmarker, hand_landmarker, object_detector


def _capture_loop():
    global _latest_frame, _latest_jpeg, _running, _camera_error
    global driver_state, driver_ear, driver_mar, phone_detected, driver_alert, driver_alert_key, buzzer_level

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        _camera_error = "تعذر فتح الكاميرا (Camera 0)"
        print(f"⚠️ {_camera_error}")
        _running = False
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    print("📸 ADAS Camera opened (640x480, low-latency)")

    face_landmarker, hand_landmarker, object_detector = _create_detectors()

    # Calibration state (4 seconds, matching ADAS.ipynb)
    is_calibrated = False
    calib_start_time = time.time()
    calib_ears, calib_mars = [], []
    base_ear, base_mar = 0.25, 0.20

    # Timing trackers matching ADAS.ipynb
    eye_closed_start_time = None
    yawn_start_time = None
    phone_interaction_start_time = None
    last_phone_seen_time = 0.0
    distraction_start_time = None
    stress_start_time = None

    smoothed_yaw = 0.0
    alpha = 0.3
    frame_idx = 0
    cached_phone_detected = False
    cached_phone_high_conf = False
    cached_phone_boxes = []

    face_mesh_spec = vision.drawing_utils.DrawingSpec(color=(0, 255, 0), thickness=1, circle_radius=1)
    hand_lm_spec = vision.drawing_utils.DrawingSpec(color=(0, 0, 255), thickness=2, circle_radius=2)
    hand_conn_spec = vision.drawing_utils.DrawingSpec(color=(255, 255, 255), thickness=2, circle_radius=2)

    try:
        while _running:
            ret, image = cap.read()
            if not ret:
                time.sleep(0.02)
                continue

            frame_idx += 1
            image = cv2.flip(image, 1)
            h, w, _ = image.shape
            image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image_rgb)
            now = time.time()

            status_text = "SAFE & FOCUSED"
            status_color = (0, 255, 0)
            dbg_ear, dbg_mar, dbg_yaw = 0.28, 0.15, 0.0

            # 1. Phone detection via EfficientDet-Lite2 (every 4th frame for zero-lag FPS)
            if object_detector is not None and (frame_idx % 4 == 1):
                c_det = False
                c_high = False
                c_boxes = []
                obj_result = object_detector.detect(mp_image)
                for det in obj_result.detections:
                    for cat in det.categories:
                        cname = (cat.category_name or "").lower()
                        score = float(cat.score or 0.0)
                        if ("cell phone" in cname and score >= 0.22) or ("remote" in cname and score >= 0.35):
                            c_det = True
                            if "cell phone" in cname and score >= 0.36:
                                c_high = True
                            bb = det.bounding_box
                            x1 = max(0, int(bb.origin_x))
                            y1 = max(0, int(bb.origin_y))
                            x2 = min(w, int(bb.origin_x + bb.width))
                            y2 = min(h, int(bb.origin_y + bb.height))
                            c_boxes.append((x1, y1, x2, y2, score))
                            break
                cached_phone_detected = c_det
                cached_phone_high_conf = c_high
                cached_phone_boxes = c_boxes

            phone_detected_frame = cached_phone_detected
            phone_high_conf = cached_phone_high_conf
            phone_boxes = [(x1, y1, x2, y2) for (x1, y1, x2, y2, _) in cached_phone_boxes]
            for (x1, y1, x2, y2, sc) in cached_phone_boxes:
                cv2.rectangle(image, (x1, y1), (x2, y2), (0, 0, 255), 2)
                cv2.putText(image, f"CELL PHONE {sc:.2f}", (x1, max(15, y1 - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)

            # 2. Hand detection
            hand_results = hand_landmarker.detect(mp_image)
            hand_using_phone = False
            hand_on_head = False
            hand_points = []

            if hand_results.hand_landmarks:
                for hand_lms in hand_results.hand_landmarks:
                    vision.drawing_utils.draw_landmarks(
                        image,
                        hand_lms,
                        vision.HandLandmarksConnections.HAND_CONNECTIONS,
                        hand_lm_spec,
                        hand_conn_spec,
                    )
                    for lm in hand_lms:
                        hand_points.append((int(lm.x * w), int(lm.y * h)))

            for (px1, py1, px2, py2) in phone_boxes:
                for (hx, hy) in hand_points:
                    if px1 - 80 <= hx <= px2 + 80 and py1 - 80 <= hy <= py2 + 80:
                        hand_using_phone = True
                        break
                if hand_using_phone:
                    break

            # Also count visible phone (high confidence or held near hand) with 0.6s frame-drop smoothing
            phone_active_now = phone_detected_frame and (hand_using_phone or phone_high_conf or len(hand_points) > 0)
            if phone_active_now:
                last_phone_seen_time = now
                if phone_interaction_start_time is None:
                    phone_interaction_start_time = now
            elif now - last_phone_seen_time > 0.6:
                phone_interaction_start_time = None

            # 3. Face mesh + EAR / MAR / Head Yaw
            face_results = face_landmarker.detect(mp_image)
            is_fainting = False
            is_drowsy = False
            is_phone_use = False
            is_distracted = False
            is_stressed = False
            is_yawning = False

            if face_results.face_landmarks:
                for face_lms in face_results.face_landmarks:
                    vision.drawing_utils.draw_landmarks(
                        image=image,
                        landmark_list=face_lms,
                        connections=vision.FaceLandmarksConnections.FACE_LANDMARKS_TESSELATION,
                        landmark_drawing_spec=None,
                        connection_drawing_spec=face_mesh_spec,
                    )

                    nose_y = face_lms[1].y * h
                    if hand_results.hand_landmarks:
                        for hand_lms in hand_results.hand_landmarks:
                            wrist_y = hand_lms[0].y * h
                            if wrist_y < nose_y:
                                hand_on_head = True

                    # Head pose yaw
                    face_3d, face_2d = [], []
                    for idx in HEAD_POSE_INDICES:
                        lm = face_lms[idx]
                        x, y = int(lm.x * w), int(lm.y * h)
                        face_2d.append([x, y])
                        face_3d.append([x, y, lm.z])
                    face_2d_np = np.array(face_2d, dtype=np.float64)
                    face_3d_np = np.array(face_3d, dtype=np.float64)
                    cam_matrix = np.array([[w, 0, w / 2], [0, w, h / 2], [0, 0, 1]], dtype=np.float64)
                    dist_matrix = np.zeros((4, 1), dtype=np.float64)
                    _, rot_vec, _ = cv2.solvePnP(face_3d_np, face_2d_np, cam_matrix, dist_matrix)
                    rmat, _ = cv2.Rodrigues(rot_vec)
                    angles, _, _, _, _, _ = cv2.RQDecomp3x3(rmat)

                    raw_yaw = angles[1] * 360
                    smoothed_yaw = (alpha * raw_yaw) + ((1 - alpha) * smoothed_yaw)
                    dbg_yaw = smoothed_yaw

                    left_ear = calculate_normalized_ear(LEFT_EYE, face_lms, w, h)
                    right_ear = calculate_normalized_ear(RIGHT_EYE, face_lms, w, h)
                    avg_ear = (left_ear + right_ear) / 2.0
                    mar = calculate_normalized_mar(face_lms, w, h)
                    dbg_ear, dbg_mar = avg_ear, mar

                    # 4-second calibration
                    if not is_calibrated:
                        calib_ears.append(avg_ear)
                        calib_mars.append(mar)
                        cv2.rectangle(image, (10, 10), (500, 70), (20, 20, 20), -1)
                        cv2.putText(image, "CALIBRATING... LOOK FORWARD", (20, 48),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                        if now - calib_start_time > 4.0 and calib_ears:
                            base_ear = float(np.median(calib_ears))
                            base_mar = float(np.median(calib_mars))
                            is_calibrated = True
                        ok_c, buf_c = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 65])
                        with _lock:
                            _latest_frame = image
                            if ok_c:
                                _latest_jpeg = buf_c.tobytes()
                        continue

                    # 1. Drowsiness & Fainting
                    ear_threshold = base_ear * 0.58
                    if avg_ear < ear_threshold:
                        if eye_closed_start_time is None:
                            eye_closed_start_time = now
                        closed_duration = now - eye_closed_start_time
                        if closed_duration >= 3.0:
                            is_fainting = True
                        elif closed_duration >= 1.0:
                            is_drowsy = True
                    else:
                        eye_closed_start_time = None

                    # 2. Distraction (Head Yaw - large turn left/right sustained for 30s)
                    if abs(smoothed_yaw) > 25:
                        if distraction_start_time is None:
                            distraction_start_time = now
                        elif now - distraction_start_time >= 30.0:
                            is_distracted = True
                    else:
                        distraction_start_time = None

                    # 3. Phone interaction (triggers after 0.45s of holding/using phone)
                    if phone_interaction_start_time is not None and (now - phone_interaction_start_time >= 0.45):
                        is_phone_use = True

                    # 4. Stress (hand on head)
                    if hand_on_head:
                        if stress_start_time is None:
                            stress_start_time = now
                        elif now - stress_start_time >= 0.8:
                            is_stressed = True
                    else:
                        stress_start_time = None

                    # 5. Yawning (MAR)
                    if mar > (base_mar * 2.2):
                        if yawn_start_time is None:
                            yawn_start_time = now
                        elif now - yawn_start_time >= 1.2:
                            is_yawning = True
                    else:
                        yawn_start_time = None
            else:
                if phone_interaction_start_time is not None and (now - phone_interaction_start_time >= 0.45):
                    is_phone_use = True
                if distraction_start_time is None:
                    distraction_start_time = now
                elif now - distraction_start_time >= 30.0:
                    is_distracted = True

            # Determine unified state & update telemetry (buzzer + voice key match ADAS.ipynb)
            if is_fainting:
                status_text = "SOS: FAINTING / EMERGENCY!"
                status_color = (0, 0, 255)
                new_state = "Drowsy"
                new_buzzer = 3
                new_alert_key = "FAINTING"
                new_alert = "🚨 تنبيه طوارئ، السائق فاقد للوعي!"
            elif is_phone_use:
                status_text = "DISTRACTED: PHONE USAGE!"
                status_color = (0, 0, 255)
                new_state = "Distracted"
                new_buzzer = 2
                new_alert_key = "PHONE"
                new_alert = "📱 انتبه، استخدام الهاتف ممنوع أثناء القيادة!"
            elif is_drowsy:
                status_text = "DROWSY - SLEEPING!"
                status_color = (0, 0, 255)
                new_state = "Drowsy"
                new_buzzer = 2
                new_alert_key = "DROWSY"
                new_alert = "🚨 انتبه، استيقظ وركز في الطريق!"
            elif is_stressed:
                status_text = "STRESS / ANGER DETECTED!"
                status_color = (0, 0, 255)
                new_state = "Fatigued"
                new_buzzer = 2
                new_alert_key = "STRESS"
                new_alert = "😤 يرجى الهدوء والحفاظ على أعصابك أثناء القيادة"
            elif is_distracted:
                status_text = "DISTRACTED: LOOKING AWAY!"
                status_color = (0, 165, 255)
                new_state = "Distracted"
                new_buzzer = 1
                new_alert_key = "DISTRACTION"
                new_alert = "👀 انتبه للطريق، لا تتلفت كثيراً"
            elif is_yawning:
                status_text = "FATIGUE - YAWNING!"
                status_color = (0, 165, 255)
                new_state = "Fatigued"
                new_buzzer = 1
                new_alert_key = "YAWN"
                new_alert = "🥱 يبدو أنك مرهق، خذ قسطاً من الراحة"
            else:
                status_text = "SAFE & FOCUSED"
                status_color = (0, 255, 0)
                new_state = "Normal"
                new_buzzer = 0
                new_alert_key = ""
                new_alert = "✅ السائق منتبه وطبيعي"

            # HUD overlay matching ADAS.ipynb
            cv2.rectangle(image, (10, 10), (540, 118), (20, 20, 20), -1)
            cv2.putText(image, f"STATUS: {status_text}", (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, status_color, 2)
            cv2.putText(image, f"EAR:{dbg_ear:.2f} | MAR:{dbg_mar:.2f} | Yaw:{dbg_yaw:.1f}",
                        (20, 72), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)
            cv2.putText(
                image,
                f"Phone:{'Yes' if phone_detected_frame else 'No'} | Hand Near Phone:{'Yes' if hand_using_phone else 'No'} | Stress:{'Yes' if hand_on_head else 'No'}",
                (20, 102),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (0, 255, 255),
                1,
            )

            ok_j, buf_j = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 65])
            with _lock:
                _latest_frame = image
                if ok_j:
                    _latest_jpeg = buf_j.tobytes()
                driver_state = new_state
                driver_ear = round(dbg_ear, 2)
                driver_mar = round(dbg_mar, 2)
                phone_detected = bool(phone_detected_frame or is_phone_use)
                driver_alert = new_alert
                driver_alert_key = new_alert_key
                buzzer_level = new_buzzer
    finally:
        face_landmarker.close()
        hand_landmarker.close()
        if object_detector is not None:
            object_detector.close()
        cap.release()
        with _lock:
            _latest_frame = None
            _latest_jpeg = None
        print("📸 ADAS Camera released")
