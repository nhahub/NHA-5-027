import cv2
import time
import requests
import sys

API_URL = "http://127.0.0.1:8000/adas/update"

print("=" * 65)
print("     🇪🇬 EGYPT ADAS - LIVE CAMERA & TELEMETRY MONITOR")
print("=" * 65)
print("📡 المتصل بسيرفر المنصة على:", API_URL)
print("💡 الأزرار التفاعلية لاختبار حالات السائق:")
print("   [D] -> تبديل لحالة النعاس (Drowsy) وإرسال تنبيه مباشر للخريطة")
print("   [F] -> تبديل لحالة الإرهاق والتثاؤب (Fatigued)")
print("   [S] -> تبديل لتشتت الانتباه واستخدام الموبايل (Distracted)")
print("   [N] -> السائق في حالة انتباه طبيعية (Normal)")
print("   [Q] -> إنهاء البرنامج")
print("=" * 65)

def main():
    cap = cv2.VideoCapture(0)
    has_cam = cap.isOpened()
    if has_cam:
        print("✅ تم فتح كاميرا الجهاز بنجاح (Camera 0)!")
    else:
        print("⚠️ جاري العمل في وضع المراقبة الافتراضي.")

    current_state = "Normal"
    ear = 0.28
    mar = 0.15
    alert_msg = "السائق منتبه وطبيعي"
    last_post_time = 0

    while True:
        frame = None
        if has_cam:
            ret, frame = cap.read()
            if not ret:
                frame = None

        if frame is None:
            # لو مفيش كاميرا أو في خلفية، نصنع إطار رسومي
            import numpy as np
            frame = np.zeros((400, 600, 3), dtype=np.uint8)

        # إرسال الحالة الحية للمنصة كل 800 مللي ثانية
        now = time.time()
        if now - last_post_time >= 0.8:
            last_post_time = now
            try:
                requests.post(API_URL, json={
                    "driver_state": current_state,
                    "ear": float(ear),
                    "mar": float(mar),
                    "phone_detected": current_state == "Distracted",
                    "alert_message": alert_msg
                }, timeout=1.0)
            except Exception:
                pass

        # عرض البيانات على الشاشة
        color = (0, 255, 0) if current_state == "Normal" else ((0, 165, 255) if current_state == "Fatigued" else (0, 0, 255))
        cv2.putText(frame, f"ADAS Driver State: {current_state}", (25, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)
        cv2.putText(frame, f"EAR: {ear:.2f} | MAR: {mar:.2f}", (25, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.putText(frame, f"Live Telemetry Status: {alert_msg}", (25, 125), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        cv2.putText(frame, "Hotkeys: [D]=Drowsy | [N]=Normal | [F]=Fatigued | [S]=Distracted | [Q]=Quit", (20, 380), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)

        cv2.imshow("Egypt ADAS Live Driver Monitor", frame)
        key = cv2.waitKey(30) & 0xFF

        if key == ord('q'):
            break
        elif key == ord('d'):
            current_state = "Drowsy"
            ear = 0.16
            alert_msg = "🚨 رصد نعاس وإغلاق العين!"
            print("🚨 تم التبديل لحالة النعاس (Drowsy) وإرسال التنبيه للخريطة!")
        elif key == ord('f'):
            current_state = "Fatigued"
            mar = 0.42
            alert_msg = "🥱 رصد إرهاق وتثاؤب متكرر!"
            print("🥱 تم التبديل لحالة الإرهاق (Fatigued)!")
        elif key == ord('s'):
            current_state = "Distracted"
            alert_msg = "📱 رصد تشتت واستخدام الهاتف!"
            print("📱 تم التبديل لحالة التشتت (Distracted)!")
        elif key == ord('n'):
            current_state = "Normal"
            ear = 0.28
            mar = 0.15
            alert_msg = "✅ السائق طبيعي ومنتبه"
            print("✅ تم التبديل للحالة الطبيعية (Normal)!")

    if has_cam:
        cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
