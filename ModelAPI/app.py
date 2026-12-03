import sys
import os

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

import json
import urllib.parse
import joblib
import hashlib
from gtts import gTTS
import os
from typing import List, Optional
from datetime import datetime, timezone
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage
import anyio
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import cv2
import numpy as np
from fastapi.responses import FileResponse, StreamingResponse, RedirectResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from database import get_db
import models_db
import schemas_db
import auth


def _to_utc_iso(dt: Optional[datetime]) -> Optional[str]:
    """Serialize naive UTC datetimes from SQLite with a trailing 'Z' so browsers convert to local time accurately."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.isoformat() + "Z"
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class WSConnectionManager:
    """إدارة اتصالات WebSocket اللحظية بين السائق والنجدة والإسعاف والمستشفى والأدمن."""
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast_event(self, event_type: str, data: dict):
        if not self.active_connections:
            return
        message = json.dumps({
            "type": event_type,
            "data": data,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }, ensure_ascii=False)
        dead = []
        for ws in list(self.active_connections):
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


ws_manager = WSConnectionManager()


def notify_ws(event_type: str, data: dict):
    """بث حدث WebSocket بأمان من داخل الدوال المتزامنة."""
    try:
        anyio.from_thread.run(ws_manager.broadcast_event, event_type, data)
    except Exception:
        pass


def _send_background_notifications(dispatch_id: str, report_text: str, profile: dict):
    """إرسال إشعارات الطوارئ في الخلفية (SMTP / Webhook) دون تأخير استجابة السائق."""
    # 1) Optional Email via SMTP env vars
    smtp_host = os.getenv("SMTP_HOST")
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASS")
    smtp_port = int(os.getenv("SMTP_PORT", "465"))
    target_email = (profile.get("family_email") or profile.get("najda_email") or "").strip()

    if smtp_host and smtp_user and smtp_pass and target_email:
        try:
            msg = EmailMessage()
            msg["Subject"] = f"🚨 تنبيه طوارئ فوري — {dispatch_id}"
            msg["From"] = smtp_user
            msg["To"] = target_email
            msg.set_content(report_text)
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(smtp_host, smtp_port, context=ctx, timeout=8) as server:
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            print(f"📧 [BG-NOTIFY] Email sent for {dispatch_id} -> {target_email}")
        except Exception as ex:
            print(f"⚠️ [BG-NOTIFY] Email failed: {ex}")

    # 2) Optional Webhook (WhatsApp Cloud / Twilio / Custom)
    webhook_url = os.getenv("EMERGENCY_WEBHOOK_URL")
    if webhook_url:
        try:
            req = urllib.request.Request(
                webhook_url,
                data=json.dumps({"dispatch_id": dispatch_id, "report": report_text}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=6):
                pass
            print(f"🔔 [BG-NOTIFY] Webhook delivered for {dispatch_id}")
        except Exception as ex:
            print(f"⚠️ [BG-NOTIFY] Webhook failed: {ex}")

    print(f"✅ [BG-NOTIFY] Background notification pipeline completed for {dispatch_id}")


# 1. تعريف التطبيق
app = FastAPI(
    title="Egypt Intelligent Mobility & Dynamic Route Safety API",
    description="نظام ذكي متكامل لتقييم وفحص قطاعات الطرق واختيار المسار الأقل خطورة ومراقبة السائق الحية",
    version="2.0"
)

# 2. السماح للواجهة (الخريطة) إنها تتصل بالسيرفر (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def add_no_cache_for_live(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/live"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response

# 2.1 ربط واجهة LiveMap كخادم ويب مباشر لتمكين حفظ كلمات المرور في متصفح Chrome/Edge
LIVE_MAP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "LiveMap")
LIVE_MAP_DIR = os.path.abspath(LIVE_MAP_DIR)
if os.path.exists(LIVE_MAP_DIR):
    app.mount("/live", StaticFiles(directory=LIVE_MAP_DIR, html=True), name="livemap")

@app.get("/", include_in_schema=False)
def root_redirect():
    return RedirectResponse(url="/live/index.html")

# 3. تحديد مسار الموديلات وتحميلها
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
US_MODEL_PATH = os.path.join(BASE_DIR, 'models', 'road_risk_model.pkl')
EGYPT_MODEL_PATH = os.path.join(BASE_DIR, 'models', 'pure_egypt_model.pkl')
XGB_MODEL_PATH = os.path.join(BASE_DIR, 'models', 'accident_severity_xgboost.pkl')

print("⏳ جاري تحميل الموديلات...")
egypt_model = None
us_model = None
xgb_model = None

try:
    egypt_model = joblib.load(EGYPT_MODEL_PATH)
    print("✅ تم تحميل الموديل المصري بنجاح!")
except Exception as e:
    print(f"⚠️ خطأ في تحميل الموديل المصري: {e}")

try:
    us_model = joblib.load(US_MODEL_PATH)
    print("✅ تم تحميل الموديل الأمريكي بنجاح!")
except Exception as e:
    print(f"⚠️ خطأ في تحميل الموديل الأمريكي: {e}")

try:
    if os.path.exists(XGB_MODEL_PATH):
        xgb_model = joblib.load(XGB_MODEL_PATH)
        print("✅ تم تحميل موديل XGBoost بنجاح!")
except Exception as e:
    print(f"⚠️ تحذير: تعذر تحميل XGBoost: {e}")

# =========================================================
# Schemas & Data Models
# =========================================================

# حالة السائق الحية المتزامنة مع كاميرا ADAS
current_adas_telemetry = {
    "driver_state": "Normal", # Normal, Drowsy, Fatigued, Distracted
    "ear": 0.28,
    "mar": 0.15,
    "phone_detected": False,
    "alert_message": "السائق في حالة انتباه طبيعية",
    "alert_key": "",
    "buzzer_level": 0,
    "is_active": False,
    "last_updated": datetime.now().isoformat()
}

class ADASStateUpdate(BaseModel):
    driver_state: str
    ear: Optional[float] = 0.28
    mar: Optional[float] = 0.15
    phone_detected: Optional[bool] = False
    alert_message: Optional[str] = ""

class TrafficInput(BaseModel):
    hour: int
    day_of_week: str
    temperature_c: float
    humidity_pct: float
    wind_speed_ms: float
    current_speed: float
    weather_encoded: str
    adas_encoded: str

class SectionInput(BaseModel):
    section_index: int
    lat: float
    lon: float
    current_speed: float = 60.0
    free_flow_speed: float = 60.0
    delay_seconds: int = 0
    has_incident: bool = False
    incident_type: str = "None" # "ROAD_CLOSED", "ACCIDENT", "ROAD_WORK", "JAM", "None"
    road_name: Optional[str] = "قطاع طريق"

class RouteEvaluationInput(BaseModel):
    route_index: int
    route_name: str = "مسار بديل"
    total_distance_km: float
    total_time_minutes: float
    driver_state: str = "Normal" # Normal, Drowsy, Fatigued, Distracted
    weather_condition: str = "Sunny"
    temperature_c: float = 28.0
    humidity_pct: float = 50.0
    wind_speed_ms: float = 4.0
    sections: List[SectionInput]

class RoutesEvaluationRequest(BaseModel):
    routes: List[RouteEvaluationInput]

class LiveMonitoringInput(BaseModel):
    upcoming_distance_meters: float
    current_speed: float
    free_flow_speed: float
    has_incident: bool = False
    incident_type: str = "None"
    driver_state: str = "Normal"
    weather_condition: str = "Sunny"
    lookahead_15min_risk_score: Optional[float] = None
    lookahead_15min_eta_min: Optional[int] = None
    temperature_c: float = 26.0
    humidity: float = 45.0
    wind_speed: float = 8.0
    delay_seconds: float = 0.0

# =========================================================
# Helpers
# =========================================================

DAYS_MAPPING = {
    "Monday": 0, "Tuesday": 1, "Wednesday": 2, 
    "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6
}
WEATHER_MAPPING = {
    "Sunny": 0, "Clear": 0, "Rainy": 1, "Foggy": 2, "Stormy": 3
}
ADAS_MAPPING = {
    "Normal": 0, "Alert": 0, "Drowsy": 1, "Fatigued": 2, "Distracted": 3
}

def calculate_section_risk(section: SectionInput, driver_state: str, weather_condition: str, temp_c: float, humidity: float, wind_speed: float, hour: int, day_name: str):
    """حساب درجة خطورة سكشن محدد بناء على الذكاء الاصطناعي وظروف الطريق الحقيقية"""
    day_num = DAYS_MAPPING.get(day_name.capitalize(), 0)
    adas_num = ADAS_MAPPING.get(driver_state.capitalize(), 0)
    
    # السرعات والزحام
    current_spd = max(3.0, section.current_speed)
    ff_spd = max(40.0, section.free_flow_speed)
    speed_drop_ratio = max(0.0, (ff_spd - current_spd) / ff_spd) # من 0 إلى 1
    
    # 1. فحص الإغلاق التام للطريق
    inc_lower = section.incident_type.lower()
    is_closed = section.has_incident and any(k in inc_lower for k in [
        "road_closed", "closure", "closed", "مغلق", "إغلاق", "انقطاع"
    ])
    
    if is_closed or (current_spd < 5.0 and section.delay_seconds > 600):
        return {
            "section_index": section.section_index,
            "lat": section.lat,
            "lon": section.lon,
            "current_speed": round(current_spd, 1),
            "free_flow_speed": round(ff_spd, 1),
            "risk_score": 100.0,
            "risk_level": "CLOSED",
            "accident_probability_pct": 99.0,
            "color": "#000000",
            "has_incident": True,
            "incident_type": "ROAD_CLOSED",
            "early_warning_alert": "⛔ طريق مغلق تماماً (ممنوع المرور)"
        }

    # 2. توقع الموديل الأساسي
    base_severity = 1
    if egypt_model is not None:
        try:
            feats = [[hour, day_num, temp_c, humidity, wind_speed, current_spd, adas_num]]
            pred = egypt_model.predict(feats)[0]
            base_severity = int(pred) if str(pred).isdigit() else 2
        except Exception:
            base_severity = 2

    # 3. حساب النقاط بناء على العوامل الواقعية:
    # أ. وزن الموديل (حتى 25 نقطة)
    model_score = (base_severity / 4.0) * 25.0
    
    # ب. وزن هبوط السرعة والاختناق المروري (حتى 35 نقطة)
    congestion_score = (speed_drop_ratio ** 1.3) * 35.0
    if section.delay_seconds > 60:
        congestion_score += min(15.0, (section.delay_seconds / 60.0) * 1.5)
        
    # ج. وزن الحوادث المباشرة في السكشن (حتى 30 نقطة)
    incident_score = 0.0
    if section.has_incident:
        if "accident" in inc_lower or "حادث" in inc_lower:
            incident_score = 30.0
        elif "jam" in inc_lower or "زحام" in inc_lower:
            incident_score = 15.0
        elif "road_work" in inc_lower or "صيانة" in inc_lower:
            incident_score = 18.0
        else:
            incident_score = 10.0

    raw_risk = model_score + congestion_score + incident_score

    # د. وزن حالة الطقس الحقيقية (حتى 20 نقطة)
    weather_key = (weather_condition or "Sunny").capitalize()
    weather_score = 0.0
    if weather_key == "Stormy":
        weather_score = 20.0
    elif weather_key == "Foggy":
        weather_score = 15.0
    elif weather_key == "Rainy":
        weather_score = 12.0
    if wind_speed > 12.0:
        weather_score += 5.0
    raw_risk += weather_score

    # هـ. مضاعف حالة السائق القادمة من كاميرا ADAS
    if driver_state == "Drowsy":
        raw_risk = max(45.0, raw_risk * 1.45)
    elif driver_state == "Distracted":
        raw_risk = max(48.0, raw_risk * 1.5)
    elif driver_state == "Fatigued":
        raw_risk = max(35.0, raw_risk * 1.25)

    final_score = min(99.0, max(5.0, round(raw_risk, 1)))

    # تحديد المستوى واللون
    if final_score < 30.0:
        level = "Safe"
        color = "#188038" # أخضر
        early_warn = "✅ قطاع سالك وآمن"
    elif final_score < 60.0:
        level = "Moderate"
        color = "#f9ab00" # أصفر / برتقالي
        early_warn = "🟡 تباطؤ أو طقس متقلب - انتبه للسرعة" if weather_score > 0 else "🟡 تباطؤ متوسط - انتبه للسرعة"
    else:
        level = "High"
        color = "#d93025" # أحمر
        early_warn = "🚨 خطر تصادم وزحام حاد - خفف السرعة فوراً!"

    return {
        "section_index": section.section_index,
        "lat": section.lat,
        "lon": section.lon,
        "current_speed": round(current_spd, 1),
        "free_flow_speed": round(ff_spd, 1),
        "risk_score": final_score,
        "risk_level": level,
        "accident_probability_pct": min(95.0, round(final_score * 0.95, 1)),
        "color": color,
        "has_incident": section.has_incident,
        "incident_type": section.incident_type,
        "early_warning_alert": early_warn
    }

# =========================================================
# Endpoints
# =========================================================

# 0. Endpoints الربط الحي لكاميرا ومستشعرات ADAS
@app.post("/adas/update")
def update_adas_state(data: ADASStateUpdate):
    """تحديث حالة السائق لحظياً من كاميرا الـ ADAS"""
    global current_adas_telemetry
    current_adas_telemetry["driver_state"] = data.driver_state
    current_adas_telemetry["ear"] = data.ear
    current_adas_telemetry["mar"] = data.mar
    current_adas_telemetry["phone_detected"] = data.phone_detected
    current_adas_telemetry["alert_message"] = data.alert_message or f"تم رصد حالة: {data.driver_state}"
    current_adas_telemetry["last_updated"] = datetime.now().isoformat()
    return {"status": "success", "current_state": current_adas_telemetry}

@app.get("/adas/current")
def get_current_adas_state():
    """جلب أحدث حالة حية للسائق رصدتها الكاميرا"""
    if adas_streaming.is_running():
        tel = adas_streaming.get_telemetry()
        current_adas_telemetry.update(tel)
        current_adas_telemetry["last_updated"] = datetime.now().isoformat()
    else:
        current_adas_telemetry["is_active"] = False
        current_adas_telemetry["alert_key"] = ""
        current_adas_telemetry["buzzer_level"] = 0
    return current_adas_telemetry


@app.get("/adas/audio/{alert_key}")
def get_adas_audio(alert_key: str):
    """Serve Arabic gTTS voice alert MP3 matching ADAS.ipynb."""
    key = alert_key.strip().lower()
    if key not in {"fainting", "phone", "drowsy", "stress", "distraction", "yawn"}:
        raise HTTPException(status_code=404, detail="Unknown alert key")
    audio_path = _os.path.join(_adas_dir, "audio", f"{key}.mp3")
    if not _os.path.exists(audio_path):
        raise HTTPException(status_code=404, detail="Audio file not found")
    return FileResponse(audio_path, media_type="audio/mpeg")


@app.get("/adas/tts")
def get_dynamic_arabic_tts(text: str):
    """Generate and cache Arabic gTTS MP3 for navigation/road-hazard voice alerts."""
    clean = (text or "").strip()[:300]
    if not clean:
        raise HTTPException(status_code=400, detail="Empty text")
    cache_dir = _os.path.join(_adas_dir, "audio", "cache")
    _os.makedirs(cache_dir, exist_ok=True)
    digest = hashlib.md5(clean.encode("utf-8")).hexdigest()
    out_path = _os.path.join(cache_dir, f"{digest}.mp3")
    if not _os.path.exists(out_path):
        gTTS(text=clean, lang="ar", slow=False).save(out_path)
    return FileResponse(out_path, media_type="audio/mpeg")

# 1. Endpoint الأصلي المتوافق
@app.post("/predict/egypt")
def predict_egyptian_risk(data: TrafficInput):
    day_num = DAYS_MAPPING.get(data.day_of_week.capitalize(), 0)
    weather_num = WEATHER_MAPPING.get(data.weather_encoded.capitalize(), 0)
    adas_num = ADAS_MAPPING.get(data.adas_encoded.capitalize(), 0)

    features = [[
        data.hour,
        day_num,
        data.temperature_c,
        data.humidity_pct,
        data.wind_speed_ms,
        data.current_speed,
        adas_num
    ]]
    
    prediction_str = "Moderate"
    if egypt_model:
        try:
            pred = egypt_model.predict(features)[0]
            prediction_str = str(pred)
        except Exception:
            prediction_str = "Moderate"

    if data.adas_encoded in ["Drowsy", "Fatigued"]:
        if prediction_str in ["Minor", "Safe", "1"]:
            prediction_str = "Moderate"
            
    if data.adas_encoded == "Distracted":
        prediction_str = "High"

    if data.current_speed < 25.0 and data.adas_encoded != "Normal":
        prediction_str = "Severe"

    if prediction_str in ["Severe", "4", "Major"]:
        reason = "🚨 تحذير حرج: الطريق يحتوي على إغلاقات أو زحام شديد، وحالتك (نعسان/مرهق) لا تسمح بالقيادة إطلاقاً. توقف فوراً!"
    elif prediction_str in ["High", "3"]:
        reason = "⚠️ تحذير عالي: حالتك الحالية تشكل خطراً كبيراً على هذا المسار. يرجى تجنب القيادة أو الحذر الشديد."
    elif prediction_str in ["Moderate", "2"]:
        reason = "🟡 تنبيه: يرجى الانتباه وتخفيف السرعة. حالتك أو حالة الطريق تتطلب حذراً إضافياً."
    else:
        reason = "✅ الطريق سالك وحالتك طبيعية. رحلة آمنة ومريحة."

    return {
        "model": "Egypt ADAS Hybrid Model v2.0",
        "predicted_severity_level": prediction_str,
        "recommendation_reason": reason,
        "message": "تم التقييم بنجاح."
    }

# 2. Endpoint فحص وتقسيم المسارات واستبعاد المقفول وترشيح الأقل خطورة
@app.post("/routes/evaluate-and-recommend")
def evaluate_and_recommend_routes(request: RoutesEvaluationRequest):
    """
    فحص كل المسارات البديلة:
    1. تقسيم كل مسار إلى سكاشن وفحصها.
    2. استبعاد أي مسار يحتوي على إغلاق تام أو إصلاحات معطلة أو حادث مغلق.
    3. حساب مجموع ونسبة خطورة كل مسار وترشيح المسار الأقل خطورة للسائق.
    """
    now = datetime.now()
    hour = now.hour
    day_name = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][now.weekday()]
    
    evaluated_routes = []
    
    for route in request.routes:
        is_excluded = False
        exclusion_reason = ""
        sections_eval = []
        
        # فحص سكاشن المسار
        for sec in route.sections:
            inc_lower = sec.incident_type.lower()
            
            # فحص الإغلاقات والإصلاحات القاتلة
            is_closed = any(k in inc_lower for k in [
                "closure", "road_closed", "roadwork_blocking", "closed", 
                "مغلق", "إغلاق", "انقطاع", "قطع طريق"
            ])
            
            # لو السرعة شبه معدومة وتأخير ضخم جداً مع إغلاق
            if is_closed or (sec.current_speed < 3.0 and sec.delay_seconds > 900):
                is_excluded = True
                exclusion_reason = f"🚫 تم استبعاد هذا المسار لوجود إغلاق تام / أعمال صيانة مانعة للمرور في القطاع #{sec.section_index}"
                
            sec_res = calculate_section_risk(
                section=sec,
                driver_state=route.driver_state,
                weather_condition=route.weather_condition,
                temp_c=route.temperature_c,
                humidity=route.humidity_pct,
                wind_speed=route.wind_speed_ms,
                hour=hour,
                day_name=day_name
            )
            sections_eval.append(sec_res)
            
        # حساب النتيجة الكلية للمسار
        if sections_eval:
            scores = [s["risk_score"] for s in sections_eval]
            avg_risk = sum(scores) / len(scores)
            max_risk = max(scores)
            # النتيجة المركبة: متوسط السكاشن مع وزن لأعلى قطاع خطر
            composite_risk = round((avg_risk * 0.6) + (max_risk * 0.4), 1)
        else:
            avg_risk = 20.0
            max_risk = 20.0
            composite_risk = 20.0
            
        if is_excluded:
            route_status = "EXCLUDED"
            composite_risk = 100.0
        elif composite_risk < 35.0:
            route_status = "SAFE"
        elif composite_risk < 65.0:
            route_status = "MODERATE"
        else:
            route_status = "HIGH_RISK"
            
        evaluated_routes.append({
            "route_index": route.route_index,
            "route_name": route.route_name,
            "total_distance_km": route.total_distance_km,
            "total_time_minutes": route.total_time_minutes,
            "is_excluded": is_excluded,
            "exclusion_reason": exclusion_reason,
            "composite_risk_score": composite_risk,
            "avg_section_risk": round(avg_risk, 1),
            "max_section_risk": round(max_risk, 1),
            "route_safety_status": route_status,
            "total_sections_count": len(sections_eval),
            "sections": sections_eval,
            "is_recommended": False
        })
        
    # اختيار المسار الموصى به: الأقل خطورة من المسارات غير المستبعدة
    valid_routes = [r for r in evaluated_routes if not r["is_excluded"]]
    
    if valid_routes:
        # ترتيب المسارات حسب درجة الخطورة تصاعدياً
        valid_routes.sort(key=lambda x: x["composite_risk_score"])
        safest_route = valid_routes[0]
        safest_route["is_recommended"] = True
        
        # تبرير الترشيح
        recommendation_title = f"🛡️ تم ترشيح المسار #{safest_route['route_index'] + 1} كأفضل وأأمن مسار لسلامتك"
        recommendation_desc = (
            f"تم اختيار هذا المسار لأن معدل خطورته الإجمالي ({safest_route['composite_risk_score']}%) هو الأقل، "
            f"وجميع قطاعاته سالكة وخالية من الإغلاقات، مقارنة بباقي المسارات البديلة."
        )
    else:
        recommendation_title = "⚠️ جميع المسارات تحتوي على إغلاقات أو مخاطر جسيمة"
        recommendation_desc = "يرجى توخي الحذر الشديد أو الانتظار حتى فتح الطرق المغلقة."
        
    return {
        "status": "success",
        "total_evaluated_routes": len(evaluated_routes),
        "recommendation_title": recommendation_title,
        "recommendation_description": recommendation_desc,
        "recommended_route_index": valid_routes[0]["route_index"] if valid_routes else -1,
        "routes": evaluated_routes
    }

# 3. Endpoint المراقبة الحية أثناء حركة السائق في الطريق + التنبؤ للربع ساعة القادمة
@app.post("/monitor/upcoming-section")
def monitor_live_section(data: LiveMonitoringInput):
    """
    مراقبة السكشن القادم أثناء سير السائق مع التنبؤ باحتمالية وقوع حادث خلال الـ 15 دقيقة القادمة
    باستخدام نموذج الذكاء الاصطناعي (pure_egypt_model) + حالة السائق (ADAS) + الطقس + تباطؤ المرور.
    """
    speed_drop = max(0.0, data.free_flow_speed - data.current_speed)
    speed_drop_ratio = speed_drop / max(1.0, data.free_flow_speed)
    inc_lower = data.incident_type.lower()

    # حساب احتمالية وقوع حادث خلال الـ 15 دقيقة القادمة عبر الموديل والعوامل الحية
    now_dt = datetime.now()
    adas_num = {"Normal": 0, "Yawn": 1, "Fatigued": 1, "Phone": 2, "Distracted": 2, "Drowsy": 3, "Fainting": 4}.get(data.driver_state, 0)
    base_sev = 1
    if egypt_model is not None:
        try:
            feats = [[now_dt.hour, now_dt.weekday(), data.temperature_c, data.humidity, data.wind_speed, data.current_speed, adas_num]]
            pred = egypt_model.predict(feats)[0]
            base_sev = int(pred) if str(pred).isdigit() else 2
        except Exception:
            base_sev = 2

    ai_prob = (base_sev / 4.0) * 28.0 + (speed_drop_ratio ** 1.25) * 35.0
    if data.delay_seconds > 60:
        ai_prob += min(15.0, (data.delay_seconds / 60.0) * 1.5)
    if data.has_incident:
        ai_prob += 25.0
    w_cap = (data.weather_condition or "Sunny").capitalize()
    if w_cap == "Stormy":
        ai_prob += 20.0
    elif w_cap in ("Foggy", "Rainy"):
        ai_prob += 14.0
    if data.driver_state in ("Drowsy", "Fainting"):
        ai_prob = max(55.0, ai_prob * 1.45)
    elif data.driver_state in ("Distracted", "Phone", "Fatigued"):
        ai_prob = max(48.0, ai_prob * 1.35)

    if data.lookahead_15min_risk_score is not None:
        ai_prob = max(ai_prob, float(data.lookahead_15min_risk_score))
    predicted_15min_prob = round(min(99.0, max(5.0, ai_prob)), 1)

    has_hazard = False
    alert_type = "INFO"
    alert_category = "GENERAL"
    alert_message = ""
    voice_alert = ""

    # 1. فحص الإغلاق أو الحادثة الفعلية في القطاع القادم
    if any(k in inc_lower for k in ["closure", "road_closed", "مغلق"]):
        has_hazard = True
        alert_type = "CRITICAL"
        alert_category = "CLOSURE"
        alert_message = f"🚨 خطر جسيم: الطريق مقفول تماماً بعد {int(data.upcoming_distance_meters)} متر!"
        voice_alert = "انتبه، الطريق مغلق تماماً أمامك، توقف أو غيّر مسارك فوراً!"
    elif any(k in inc_lower for k in ["accident", "حادث"]):
        has_hazard = True
        alert_type = "CRITICAL"
        alert_category = "ACCIDENT"
        alert_message = f"⚠️ تحذير حادث: يوجد حادث سير بعد {int(data.upcoming_distance_meters)} متر!"
        voice_alert = "انتبه، يوجد حادث سير في القطاع القادم، هدئ السرعة فوراً!"
    elif predicted_15min_prob >= 60.0:
        has_hazard = True
        alert_type = "CRITICAL" if predicted_15min_prob >= 80.0 else "WARNING"
        alert_category = "PREDICTIVE_15M"
        eta_lbl = f"خلال ~{data.lookahead_15min_eta_min} دقيقة" if data.lookahead_15min_eta_min else "خلال الربع ساعة القادمة"
        alert_message = f"🔮 تنبيه تنبؤي ({eta_lbl}): احتمالية وقوع حادث بنسبة {int(round(predicted_15min_prob))}% في مسارك — هدّئ السرعة!"
        voice_alert = f"تنبيه استباقي، احتمالية وقوع حادث بنسبة {int(round(predicted_15min_prob))} في المئة خلال الربع ساعة القادمة، يرجى تهدئة السرعة والحذر!"
    elif speed_drop > 35.0: # تباطؤ فجائي حاد (Shockwave)
        has_hazard = True
        alert_type = "WARNING"
        alert_category = "SHOCKWAVE"
        alert_message = f"⚠️ تنبيه فرملة مفاجئة: توقف حاد وسرعة متدنية بعد {int(data.upcoming_distance_meters)} متر!"
        voice_alert = "تنبيه، توقف مروري مفاجئ أمامك، استعد للفرملة!"
    elif data.driver_state in ["Drowsy", "Distracted"] and (data.current_speed < 30.0 or speed_drop > 20.0):
        has_hazard = True
        alert_type = "WARNING"
        alert_category = "DRIVER_STATE"
        alert_message = f"⚠️ تنبيه انتباه: زحام أمامي وأنت في حالة ({data.driver_state})! ركز في الطريق!"
        voice_alert = "انتبه للطريق وركز أمامك، حركة المرور بطيئة!"
    elif data.weather_condition in ["Stormy", "Foggy", "Rainy"]:
        has_hazard = True
        alert_type = "WARNING"
        alert_category = "WEATHER"
        alert_message = f"🌧️ تحذير طقس ({data.weather_condition}): خفف السرعة وحافظ على مسافة أمان!"
        voice_alert = "تحذير أحوال جوية، خفف السرعة وحافظ على مسافة الأمان!"
    else:
        alert_type = "SAFE"
        alert_category = "SAFE"
        alert_message = "✅ القطاع القادم سالك وآمن."
        voice_alert = ""

    return {
        "has_hazard": has_hazard,
        "alert_type": alert_type,
        "alert_category": alert_category,
        "alert_message": alert_message,
        "voice_alert": voice_alert,
        "distance_meters": data.upcoming_distance_meters,
        "predicted_15min_accident_prob": predicted_15min_prob,
        "prediction_window_minutes": 15,
    }

import sys
import os as _os
# Add the ADAS directory to sys.path so we can import adas_streaming
_adas_dir = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'ADAS')
if _adas_dir not in sys.path:
    sys.path.insert(0, _adas_dir)

import adas_streaming  # our headless ADAS camera module
import time as _time

# ------------------------------------------------------------
# ADAS Camera Control Endpoints
# ------------------------------------------------------------

@app.post("/adas/start")
def adas_start():
    """Start the ADAS camera processing in a background thread."""
    if adas_streaming.is_running():
        return {"status": "already_running"}
    started = adas_streaming.start()
    if not started:
        raise HTTPException(status_code=500, detail=adas_streaming.get_camera_error() or "تعذر تشغيل كاميرا ADAS")
    return {"status": "started"}


@app.post("/adas/stop")
def adas_stop():
    """Stop the ADAS camera processing."""
    if not adas_streaming.is_running():
        return {"status": "already_stopped"}
    adas_streaming.stop()
    return {"status": "stopped"}


def _mjpeg_generator():
    """Yield MJPEG frames from the ADAS streaming module."""
    while adas_streaming.is_running():
        jpeg = adas_streaming.get_latest_jpeg()
        if jpeg is not None:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + jpeg + b'\r\n')
        _time.sleep(0.04)  # ~25 fps


@app.get("/video_feed")
def video_feed():
    """Stream ADAS-processed video as MJPEG."""
    return StreamingResponse(
        _mjpeg_generator(),
        media_type='multipart/x-mixed-replace; boundary=frame'
    )


# ------------------------------------------------------------
# Driver Profile, Najda SOS Emergency Dispatch & Trip Logs
# ------------------------------------------------------------
_ROOT_DIR = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))
_DB_DIR = _os.path.join(_ROOT_DIR, "DB")
_PROFILE_PATH = _os.path.join(_DB_DIR, "driver_profile.json")
_DISPATCH_LOG_PATH = _os.path.join(_DB_DIR, "emergency_dispatches.jsonl")
_EVENTS_LOG_PATH = _os.path.join(_adas_dir, "adas_events.jsonl")

DEFAULT_DRIVER_PROFILE = {
    "full_name": "فارس علي (سائق تجريبي)",
    "national_id": "29901011234567",
    "id_card_photo_url": "",
    "driver_phone": "01009614120",
    "driver_email": "driver.test@egyptmobility.local",
    "family_phone": "01009614120",
    "najda_phone": "01150878357",
    "najda_email": "najda.test@egyptmobility.local",
    "blood_type": "O+",
    "chronic_conditions": "لا يوجد",
    "allergies": "لا يوجد",
    "emergency_notes": "لا توجد موانع طبية",
    "test_mode": True,
}


class DriverProfileModel(BaseModel):
    full_name: str = "فارس علي (سائق تجريبي)"
    national_id: str = "29901011234567"
    id_card_photo_url: Optional[str] = ""
    driver_phone: str = "01009614120"
    driver_email: Optional[str] = ""
    family_phone: Optional[str] = "01009614120"
    najda_phone: str = "01150878357"
    najda_email: Optional[str] = ""
    blood_type: Optional[str] = "O+"
    chronic_conditions: Optional[str] = "لا يوجد"
    allergies: Optional[str] = "لا يوجد"
    emergency_notes: Optional[str] = ""
    test_mode: bool = True


class EmergencyDispatchRequest(BaseModel):
    trigger_type: str = "FAINTING"  # FAINTING | MANUAL_SOS | WITNESS_REPORT
    lat: Optional[float] = None
    lon: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    driver_state: str = "Drowsy"
    ear: Optional[float] = 0.0
    notes: Optional[str] = ""
    snapshot_b64: Optional[str] = None
    profile: Optional[DriverProfileModel] = None
    driver_name: Optional[str] = None
    blood_type: Optional[str] = None
    chronic_conditions: Optional[str] = None
    allergies: Optional[str] = None
    phone: Optional[str] = None
    location_name: Optional[str] = None
    witness_name: Optional[str] = None
    witness_phone: Optional[str] = None
    incident_category: Optional[str] = "تصادم سيارات"
    estimated_casualties: Optional[int] = 0


class AdasEventLogRequest(BaseModel):
    event_type: str  # TRIP_SUMMARY | ADAS_ALERT
    driver_state: Optional[str] = "Normal"
    safety_score: Optional[int] = 100
    distance_km: Optional[float] = 0.0
    duration_minutes: Optional[int] = 0
    details: Optional[dict] = None


def _load_driver_profile() -> dict:
    _os.makedirs(_DB_DIR, exist_ok=True)
    if _os.path.exists(_PROFILE_PATH):
        try:
            with open(_PROFILE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = dict(DEFAULT_DRIVER_PROFILE)
            merged.update(data)
            return merged
        except Exception:
            pass
    return dict(DEFAULT_DRIVER_PROFILE)


def _format_egypt_whatsapp(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if digits.startswith("0") and len(digits) == 11:
        return "2" + digits
    if digits.startswith("20"):
        return digits
    return digits or "201150878357"


@app.get("/driver/profile")
def get_driver_profile():
    return _load_driver_profile()


@app.post("/driver/profile")
def save_driver_profile(profile: DriverProfileModel):
    _os.makedirs(_DB_DIR, exist_ok=True)
    data = profile.model_dump()
    with open(_PROFILE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return {"status": "saved", "profile": data}


def _haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance in kilometers between two GPS coordinates using Haversine formula."""
    import math
    R = 6371.0  # Earth radius in kilometers
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


@app.post("/emergency/dispatch")
def dispatch_najda_emergency(req: EmergencyDispatchRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Log an SOS emergency dispatch to Najda (with safe test mode), save incident snapshot, and build ready WhatsApp/Email links."""
    _os.makedirs(_DB_DIR, exist_ok=True)
    profile = req.profile.model_dump() if req.profile else _load_driver_profile()
    if req.driver_name:
        profile["full_name"] = req.driver_name
    if req.blood_type:
        profile["blood_type"] = req.blood_type
    if req.chronic_conditions:
        profile["chronic_conditions"] = req.chronic_conditions
    if req.allergies:
        profile["allergies"] = req.allergies
    if req.phone:
        profile["driver_phone"] = req.phone

    lat_val = req.lat if req.lat is not None else (req.latitude if req.latitude is not None else 30.06)
    lon_val = req.lon if req.lon is not None else (req.longitude if req.longitude is not None else 31.24)

    now_iso = datetime.now().isoformat(timespec="seconds")
    dispatch_id = f"SOS-{int(datetime.now().timestamp())}"
    maps_link = f"https://maps.google.com/?q={lat_val:.6f},{lon_val:.6f}"

    is_witness = req.trigger_type == "WITNESS_REPORT"
    if is_witness:
        trigger_label = "👁️ بلاغ شاهد عيان عن حادث على الطريق"
        dispatch_id = f"WITNESS-{int(datetime.now().timestamp())}"
    elif req.trigger_type == "FAINTING":
        trigger_label = "إغماء السائق وفقدان الوعي (ADAS)"
    else:
        trigger_label = "استغاثة طوارئ يدوية (SOS)"

    blood_type = "غير مطلوب (شاهد عيان)" if is_witness else profile.get("blood_type", "غير محدد")
    chronic = "غير مطلوب" if is_witness else profile.get("chronic_conditions", "لا يوجد")
    allergies = "غير مطلوب" if is_witness else profile.get("allergies", "لا يوجد")
    med_notes = "" if is_witness else profile.get("emergency_notes", "")

    # Save snapshot if available from ADAS camera or frontend
    snapshots_dir = _os.path.join(_DB_DIR, "snapshots")
    _os.makedirs(snapshots_dir, exist_ok=True)
    snapshot_url = None
    snapshot_filename = f"{dispatch_id}.jpg"
    full_snap_path = _os.path.join(snapshots_dir, snapshot_filename)

    try:
        if adas_streaming.is_running():
            jpeg_bytes = adas_streaming.get_latest_jpeg()
            if jpeg_bytes:
                with open(full_snap_path, "wb") as sf:
                    sf.write(jpeg_bytes)
                snapshot_url = f"/emergency/snapshot/{snapshot_filename}"
        elif req.snapshot_b64:
            import base64
            b64_data = req.snapshot_b64.split(",")[-1]
            with open(full_snap_path, "wb") as sf:
                sf.write(base64.b64decode(b64_data))
            snapshot_url = f"/emergency/snapshot/{snapshot_filename}"
    except Exception as e:
        print(f"⚠️ خطأ أثناء حفظ لقطة الطوارئ: {e}")

    if is_witness:
        reporter_name = req.witness_name or profile.get("full_name") or "مواطن / شاهد عيان"
        reporter_phone = req.witness_phone or profile.get("driver_phone") or "غير متوفر"
        report_text = (
            f"👁️ بلاغ شاهد عيان عن حادث على الطريق ({'وضع اختبار آمن' if profile.get('test_mode', True) else 'بلاغ رسمي'})\n"
            f"رقم البلاغ: {dispatch_id}\n"
            f"نوع الحادث المرصود: {req.incident_category or 'حادث تصادم'}\n"
            f"تقدير المصابين: {req.estimated_casualties or 'غير محدد'}\n"
            f"اسم الشاهد المبلغ: {reporter_name}\n"
            f"هاتف الشاهد: {reporter_phone}\n"
            f"الموقع الجغرافي للحادث: {lat_val:.5f}, {lon_val:.5f}\n"
            f"المكان التقريبي: {req.location_name or 'طريق مباشر'}\n"
            f"رابط الخريطة: {maps_link}\n"
            f"التوقيت: {now_iso}\n"
            f"ملاحظات الشاهد: {req.notes or 'بلاغ عاجل لطلب النجدة والإسعاف'}"
        )
    else:
        report_text = (
            f"🚨 بلاغ طوارئ عاجل ({'وضع اختبار آمن' if profile.get('test_mode', True) else 'بلاغ رسمي'})\n"
            f"رقم البلاغ: {dispatch_id}\n"
            f"السبب: {trigger_label}\n"
            f"اسم السائق: {profile.get('full_name')}\n"
            f"الرقم القومي: {profile.get('national_id')}\n"
            f"هاتف السائق: {profile.get('driver_phone')}\n"
            f"هاتف أحد الأهل: {profile.get('family_phone')}\n"
            f"🩸 فصيلة الدم: {blood_type}\n"
            f"🏥 أمراض مزمنة: {chronic}\n"
            f"⚠️ حساسية أدوية: {allergies}\n"
            f"الموقع الجغرافي: {lat_val:.5f}, {lon_val:.5f}\n"
            f"رابط الخريطة: {maps_link}\n"
            f"التوقيت: {now_iso}"
        )
        if med_notes:
            report_text += f"\nملاحظات طبية إضافية: {med_notes}"
    # ── التوجيه الجغرافي الذكي لأقرب وحدة نجدة ومستشفى ──
    all_units = db.query(models_db.NajdaUnit).all()
    assigned_unit = None
    min_unit_dist = float("inf")
    for u in all_units:
        if u.latitude is not None and u.longitude is not None:
            dist = _haversine_distance_km(lat_val, lon_val, u.latitude, u.longitude)
            if dist < min_unit_dist:
                min_unit_dist = dist
                assigned_unit = u

    all_hosps = db.query(models_db.Hospital).all()
    assigned_hospital = None
    min_hosp_dist = float("inf")
    available_hosps = [
        h for h in all_hosps
        if (h.is_accepting_emergencies is not False) and (h.available_emergency_beds or 0) > 0
    ]
    candidate_hosps = available_hosps if available_hosps else all_hosps
    for h in candidate_hosps:
        if h.latitude is not None and h.longitude is not None:
            dist = _haversine_distance_km(lat_val, lon_val, h.latitude, h.longitude)
            if dist < min_hosp_dist:
                min_hosp_dist = dist
                assigned_hospital = h

    target_najda_phone = assigned_unit.direct_phone if (assigned_unit and assigned_unit.direct_phone) else profile.get("najda_phone", "01150878357")

    if assigned_unit:
        report_text += f"\n🚔 الوحدة المسند إليها البلاغ: {assigned_unit.unit_name} (المسافة: {min_unit_dist:.1f} كم)"
    if assigned_hospital:
        report_text += f"\n🏥 أقرب مستشفى طوارئ: {assigned_hospital.hospital_name} ({assigned_hospital.district} - المسافة: {min_hosp_dist:.1f} كم - هاتف: {assigned_hospital.emergency_phone})"

    if snapshot_url:
        report_text += f"\n📸 رابط صورة الحادث: http://127.0.0.1:8000{snapshot_url}"

    najda_wa = _format_egypt_whatsapp(target_najda_phone)
    family_wa = _format_egypt_whatsapp(profile.get("family_phone", "01009614120"))
    encoded_msg = urllib.parse.quote(report_text)

    record = {
        "dispatch_id": dispatch_id,
        "timestamp": now_iso,
        "trigger_type": req.trigger_type,
        "trigger_label": trigger_label,
        "lat": lat_val,
        "lon": lon_val,
        "maps_link": maps_link,
        "driver_state": req.driver_state,
        "ear": req.ear,
        "notes": req.notes,
        "snapshot_url": snapshot_url,
        "blood_type": blood_type,
        "chronic_conditions": chronic,
        "allergies": allergies,
        "emergency_notes": med_notes,
        "assigned_najda_unit_id": assigned_unit.id if assigned_unit else None,
        "assigned_najda_unit_name": assigned_unit.unit_name if assigned_unit else None,
        "assigned_najda_distance_km": round(min_unit_dist, 1) if assigned_unit else None,
        "destination_hospital_id": assigned_hospital.id if assigned_hospital else None,
        "destination_hospital_name": assigned_hospital.hospital_name if assigned_hospital else None,
        "destination_hospital_distance_km": round(min_hosp_dist, 1) if assigned_hospital else None,
        "target_najda_phone": target_najda_phone,
        "target_najda_email": profile.get("najda_email", ""),
        "driver_name": profile.get("full_name"),
        "driver_phone": profile.get("driver_phone"),
        "driver_national_id": profile.get("national_id"),
        "family_phone": profile.get("family_phone"),
        "test_mode": bool(profile.get("test_mode", True)),
        "status": "DISPATCHED_TEST_MODE" if profile.get("test_mode", True) else "DISPATCHED_LIVE",
        "report_text": report_text,
    }

    with open(_DISPATCH_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    # ============================================================
    # حفظ البلاغ في قاعدة البيانات المركزية (جدول الحوادث والطوارئ)
    # ============================================================
    try:
        new_disp = models_db.EmergencyDispatch(
            dispatch_code=dispatch_id,
            trigger_type=req.trigger_type,
            driver_state=req.driver_state,
            ear_reading=req.ear,
            latitude=lat_val,
            longitude=lon_val,
            google_maps_link=maps_link,
            assigned_najda_unit_id=assigned_unit.id if assigned_unit else None,
            destination_hospital_id=assigned_hospital.id if assigned_hospital else None,
            snapshot_url=snapshot_url,
            report_text=report_text,
            is_test_mode=bool(profile.get("test_mode", True)),
            status="PENDING",
            triggered_at=datetime.utcnow()
        )
        db.add(new_disp)

        if is_witness:
            loc_title = f"👁️ بلاغ شاهد عيان: {req.incident_category or 'حادث على الطريق'} — {req.location_name or 'موقع مباشر'}"
            inc_type = f"بلاغ شاهد عيان ({req.incident_category or 'حادث'})"
            primary_c = f"رصد حادث بواسطة شاهد عيان: {req.notes or 'تصادم / حادث سير'}"
            inv_notes = f"بلاغ وارد من شاهد عيان على الطريق.\nاسم المبلغ: {req.witness_name or 'شاهد عيان'} | هاتف: {req.witness_phone or 'غير مسجل'}\nنوع الحادث: {req.incident_category}\nالموقع: {maps_link}"
            cas_count = req.estimated_casualties or 1
        else:
            loc_title = req.location_name or f"استغاثة طوارئ SOS — {profile.get('full_name', 'السائق')}"
            inc_type = "استغاثة طوارئ SOS" if req.trigger_type == "MANUAL_SOS" else "إغماء وفقدان وعي السائق (ADAS)"
            primary_c = "استغاثة طوارئ يدوية من السائق (SOS)" if req.trigger_type == "MANUAL_SOS" else "إغماء وفقدان وعي السائق (رصد ADAS)"
            inv_notes = f"بلاغ طوارئ مباشر من منظومة التنقل.\nالسائق: {profile.get('full_name')} | هاتف: {profile.get('driver_phone')}\nفصيلة الدم: {blood_type} | أمراض مزمنة: {chronic} | حساسية: {allergies}\nرابط الموقع: {maps_link}"
            cas_count = 1

        # Attach driver's registered vehicle if found
        matched_driver_id = None
        vehicle_line = ""
        d_phone = (profile.get("driver_phone") or "").strip()
        if not is_witness:
            drv_prof = None
            if d_phone:
                usr = db.query(models_db.User).filter(models_db.User.phone == d_phone).first()
                if usr and usr.driver_profile:
                    drv_prof = usr.driver_profile
            if not drv_prof:
                drv_prof = db.query(models_db.DriverProfile).first()
            if drv_prof:
                matched_driver_id = drv_prof.id
                if drv_prof.vehicles:
                    v = drv_prof.vehicles[0]
                    vehicle_line = f"\n🚗 المركبة: {v.make} {v.model} ({v.color} - {v.model_year}) | لوحة: {v.plate_number}"
                    inv_notes += vehicle_line
                    report_text += vehicle_line

        new_acc = models_db.AccidentRecord(
            incident_code=f"ACC-{dispatch_id}",
            driver_id=matched_driver_id,
            location_name=loc_title,
            road_name="طريق مباشر (إحداثيات حية)",
            city=assigned_unit.city if assigned_unit else "القاهرة",
            latitude=lat_val,
            longitude=lon_val,
            assigned_najda_unit_id=assigned_unit.id if assigned_unit else None,
            destination_hospital_id=assigned_hospital.id if assigned_hospital else None,
            incident_type=inc_type,
            severity_level="Severe" if is_witness else "Critical",
            risk_score=85.0 if is_witness else 98.0,
            casualties_count=cas_count,
            fatalities_count=0,
            vehicles_involved_count=2 if is_witness else 1,
            primary_cause=primary_c,
            adas_driver_status=req.driver_state,
            ear_value=req.ear,
            snapshot_url=snapshot_url,
            investigation_notes=inv_notes,
            status="Open",
            created_at=datetime.utcnow()
        )
        db.add(new_acc)
        db.commit()
        db.refresh(new_acc)

        # البلاغ يُنشر لجميع سيارات الإسعاف المتاحة (AVAILABLE) ليتم قبوله حصرياً من أول سيارة تستجيب
        print(f"✅ [DATABASE] تم حفظ استغاثة الطوارئ {dispatch_id} في جدول الحوادث وإسنادها إلى وحدة {assigned_unit.unit_name if assigned_unit else 'عامة'} ومستشفى {assigned_hospital.hospital_name if assigned_hospital else 'عام'} بنجاح!")
        notify_ws("NEW_SOS", {
            "accident_id": new_acc.id,
            "incident_code": new_acc.incident_code,
            "location_name": new_acc.location_name,
            "assigned_najda_unit_id": new_acc.assigned_najda_unit_id,
            "destination_hospital_id": new_acc.destination_hospital_id,
            "status": new_acc.status,
        })
    except Exception as db_ex:
        db.rollback()
        print(f"⚠️ خطأ أثناء حفظ استغاثة الطوارئ في قاعدة البيانات: {db_ex}")

    background_tasks.add_task(_send_background_notifications, dispatch_id, report_text, profile)

    najda_email = (profile.get("najda_email") or "").strip()
    email_subject = urllib.parse.quote(f"🚨 بلاغ طوارئ سائق {dispatch_id} - {profile.get('full_name')} - فصيلة {blood_type}")

    return {
        "status": "dispatched",
        "dispatch": record,
        "channels": {
            "najda_whatsapp_url": f"https://wa.me/{najda_wa}?text={encoded_msg}",
            "family_whatsapp_url": f"https://wa.me/{family_wa}?text={encoded_msg}",
            "najda_sms_url": f"sms:{profile.get('najda_phone', '01150878357')}?body={encoded_msg}",
            "najda_tel_url": f"tel:{profile.get('najda_phone', '01150878357')}",
            "najda_mailto_url": f"mailto:{najda_email}?subject={email_subject}&body={encoded_msg}" if najda_email else "",
            "snapshot_url": f"http://127.0.0.1:8000{snapshot_url}" if snapshot_url else None,
        },
    }


@app.get("/emergency/snapshot/{filename}")
def get_emergency_snapshot(filename: str):
    """Serve saved emergency snapshot image."""
    snap_path = _os.path.join(_DB_DIR, "snapshots", filename)
    if not _os.path.exists(snap_path):
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(snap_path, media_type="image/jpeg")


@app.get("/emergency/logs")
def get_emergency_logs(limit: int = 20):
    if not _os.path.exists(_DISPATCH_LOG_PATH):
        return {"logs": []}
    rows = []
    with open(_DISPATCH_LOG_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return {"logs": list(reversed(rows[-limit:]))}


@app.post("/adas/log-event")
def log_adas_event(req: AdasEventLogRequest):
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "event_type": req.event_type,
        "driver_state": req.driver_state,
        "safety_score": req.safety_score,
        "distance_km": req.distance_km,
        "duration_minutes": req.duration_minutes,
        "details": req.details or {},
    }
    with open(_EVENTS_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"status": "logged", "entry": entry}


@app.get("/adas/events")
def get_adas_events(limit: int = 20):
    if not _os.path.exists(_EVENTS_LOG_PATH):
        return {"events": []}
    rows = []
    with open(_EVENTS_LOG_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return {"events": list(reversed(rows[-limit:]))}


# ============================================================
# Analytics Dashboard Endpoints
# ============================================================
from collections import Counter, defaultdict


def _normalize_adas_event(ev: dict) -> dict:
    """Normalize event to have consistent event_type, severity, risk_score, and features."""
    ev = dict(ev)
    etype = (ev.get("event_type") or ev.get("event") or "").strip()
    details = ev.get("details") or {}
    
    if etype == "ADAS_ALERT":
        alert_key = (details.get("alert_key") or "").upper()
        if alert_key in ("DROWSY", "SLEEP"):
            etype = "DROWSY"
            ev["severity"] = "CRITICAL"
            ev["risk_score"] = ev.get("risk_score") or 90.0
        elif alert_key in ("FAINTING", "UNCONSCIOUS"):
            etype = "FAINTING"
            ev["severity"] = "CRITICAL"
            ev["risk_score"] = ev.get("risk_score") or 98.0
        elif alert_key in ("PHONE", "USING_PHONE"):
            etype = "PHONE"
            ev["severity"] = "WARNING"
            ev["risk_score"] = ev.get("risk_score") or 65.0
        elif alert_key in ("DISTRACTION", "DISTRACTED"):
            etype = "DISTRACTED"
            ev["severity"] = "WARNING"
            ev["risk_score"] = ev.get("risk_score") or 60.0
        elif alert_key in ("YAWN", "YAWNING"):
            etype = "YAWNING"
            ev["severity"] = "WARNING"
            ev["risk_score"] = ev.get("risk_score") or 45.0
        else:
            etype = "WARNING"
            ev["severity"] = "WARNING"
            ev["risk_score"] = ev.get("risk_score") or 50.0

    ev["event_type"] = etype

    sev = (ev.get("severity") or "").strip()
    if not sev:
        if etype in ("CRITICAL", "FAINTING", "POSSIBLE_UNCONSCIOUSNESS", "DROWSY"):
            sev = "CRITICAL"
        elif etype in ("WARNING", "PHONE", "DISTRACTED", "YAWNING", "HIGH_RISK"):
            sev = "WARNING"
        elif etype in ("SAFE", "NORMAL"):
            sev = "INFO"
        elif etype == "TRIP_SUMMARY":
            sev = "TRIP"
        else:
            sev = "INFO"
        ev["severity"] = sev

    # Ensure numeric risk_score
    rs = ev.get("risk_score")
    if rs is None:
        if sev == "CRITICAL":
            ev["risk_score"] = 90.0
        elif sev == "WARNING":
            ev["risk_score"] = 55.0
        elif sev == "INFO":
            ev["risk_score"] = 10.0
        elif ev.get("safety_score") is not None:
            ev["risk_score"] = max(0.0, 100.0 - float(ev["safety_score"]))
        else:
            ev["risk_score"] = 30.0
    else:
        try:
            ev["risk_score"] = float(rs)
        except (ValueError, TypeError):
            ev["risk_score"] = 30.0

    # Normalize features EAR / MAR
    features = ev.get("features") or {}
    ear = features.get("EAR") if features else (ev.get("EAR") or details.get("ear"))
    mar = features.get("MAR") if features else (ev.get("MAR") or details.get("mar"))
    try:
        ear_val = round(float(ear), 3) if ear is not None else None
    except (ValueError, TypeError):
        ear_val = None
    try:
        mar_val = round(float(mar), 3) if mar is not None else None
    except (ValueError, TypeError):
        mar_val = None

    ev["features"] = {"EAR": ear_val, "MAR": mar_val}
    return ev


def _load_all_adas_events() -> list:
    """Load all ADAS events from the JSONL log file and normalize them."""
    events = []
    if not _os.path.exists(_EVENTS_LOG_PATH):
        return events
    with open(_EVENTS_LOG_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                raw_ev = json.loads(line)
                events.append(_normalize_adas_event(raw_ev))
            except Exception:
                pass
    return events


@app.get("/analytics/summary")
def get_analytics_summary():
    """إحصائيات عامة: عدد الأحداث، توزيع المستويات، متوسط الخطورة، وإحصائيات الرحلات."""
    events = _load_all_adas_events()
    alert_events = [ev for ev in events if ev.get("event_type") != "TRIP_SUMMARY"]
    trip_events = [ev for ev in events if ev.get("event_type") == "TRIP_SUMMARY"]

    total = len(alert_events)
    if total == 0:
        return {
            "total_events": 0,
            "severity_counts": {},
            "event_type_counts": {},
            "avg_risk_score": 0,
            "critical_count": 0,
            "warning_count": 0,
            "safe_count": 0,
            "safety_score_pct": 100,
            "total_trips": len(trip_events),
            "total_km": 0.0,
        }

    severity_counter = Counter()
    event_type_counter = Counter()
    risk_scores = []

    for ev in alert_events:
        sev = ev.get("severity", "")
        etype = ev.get("event_type", "")
        if sev:
            severity_counter[sev] += 1
        if etype:
            event_type_counter[etype] += 1
        rs = ev.get("risk_score")
        if rs is not None:
            risk_scores.append(float(rs))

    total_km = sum(float(t.get("distance_km") or 0.0) for t in trip_events)
    avg_risk = round(sum(risk_scores) / len(risk_scores), 1) if risk_scores else 0
    critical = severity_counter.get("CRITICAL", 0)
    warning = severity_counter.get("WARNING", 0)
    safe = severity_counter.get("INFO", 0)
    safety_pct = round(((total - critical) / total) * 100, 1) if total else 100

    return {
        "total_events": total,
        "severity_counts": dict(severity_counter),
        "event_type_counts": dict(event_type_counter),
        "avg_risk_score": avg_risk,
        "critical_count": critical,
        "warning_count": warning,
        "safe_count": safe,
        "safety_score_pct": safety_pct,
        "total_trips": len(trip_events),
        "total_km": round(total_km, 1),
    }


@app.get("/analytics/timeline")
def get_analytics_timeline():
    """بيانات الـ Risk Score على مدار الوقت (مجمعة بالدقيقة)."""
    events = _load_all_adas_events()
    alert_events = [ev for ev in events if ev.get("event_type") != "TRIP_SUMMARY"]
    minute_data = defaultdict(list)

    for ev in alert_events:
        ts = ev.get("timestamp", "")
        rs = ev.get("risk_score")
        if not ts or rs is None:
            continue
        try:
            minute_key = ts[:16]  # YYYY-MM-DDTHH:MM
            minute_data[minute_key].append(float(rs))
        except (ValueError, TypeError):
            pass

    timeline = []
    for minute_key in sorted(minute_data.keys()):
        scores = minute_data[minute_key]
        timeline.append({
            "time": minute_key,
            "avg_risk": round(sum(scores) / len(scores), 1),
            "max_risk": round(max(scores), 1),
            "count": len(scores),
        })

    return {"timeline": timeline}


@app.get("/analytics/alerts-distribution")
def get_alerts_distribution():
    """توزيع أنواع التنبيهات (Pie chart data)."""
    events = _load_all_adas_events()
    alert_events = [ev for ev in events if ev.get("event_type") != "TRIP_SUMMARY"]
    type_counter = Counter()
    severity_counter = Counter()

    for ev in alert_events:
        etype = ev.get("event_type", "").strip()
        sev = ev.get("severity", "").strip()
        if etype:
            type_counter[etype] += 1
        if sev and sev != "TRIP":
            severity_counter[sev] += 1

    return {
        "by_event_type": dict(type_counter),
        "by_severity": dict(severity_counter),
    }


@app.get("/analytics/recent-alerts")
def get_recent_alerts(limit: int = 30):
    """آخر التنبيهات الحرجة والتحذيرية."""
    events = _load_all_adas_events()
    alerts = [
        ev for ev in events
        if ev.get("event_type") != "TRIP_SUMMARY" and ev.get("severity", "") in ("WARNING", "CRITICAL")
    ]
    return {"alerts": list(reversed(alerts[-limit:]))}


@app.get("/analytics/driver-score-history")
def get_driver_score_history():
    """حساب Safety Score لكل يوم (لرسم Trend)."""
    events = _load_all_adas_events()
    day_data = defaultdict(lambda: {"total": 0, "critical": 0, "warning": 0, "scores": []})

    for ev in events:
        ts = ev.get("timestamp", "")
        if not ts:
            continue
        day_key = ts[:10]  # YYYY-MM-DD
        d = day_data[day_key]
        d["total"] += 1
        sev = ev.get("severity", "")
        if sev == "CRITICAL":
            d["critical"] += 1
        elif sev == "WARNING":
            d["warning"] += 1
        rs = ev.get("risk_score")
        if rs is not None:
            try:
                d["scores"].append(float(rs))
            except (ValueError, TypeError):
                pass

    history = []
    for day_key in sorted(day_data.keys()):
        d = day_data[day_key]
        avg_risk = round(sum(d["scores"]) / len(d["scores"]), 1) if d["scores"] else 0
        safety = round(((d["total"] - d["critical"]) / d["total"]) * 100, 1) if d["total"] else 100
        history.append({
            "date": day_key,
            "total_events": d["total"],
            "critical": d["critical"],
            "warning": d["warning"],
            "avg_risk_score": avg_risk,
            "safety_score_pct": safety,
        })

    return {"history": history}


# ============================================================
# Multi-Role Auth, Database & Accident Records Endpoints
# ============================================================
from fastapi import Depends
from sqlalchemy.orm import Session
from database import get_db
import models_db
import schemas_db
import auth
from seed_db import init_and_seed


@app.on_event("startup")
def on_app_startup():
    """Ensure database tables and initial seed data are initialized."""
    init_and_seed()


import smtplib
import random
import re
import time
import urllib.request
from email.message import EmailMessage

_PENDING_OTPS = {}  # key: f"{email.lower()}|{phone}" -> {email_otp, phone_otp, expires_at}
OTP_SENDER_EMAIL = os.getenv("SMTP_EMAIL", "eng.fares221199@gmail.com")
OTP_SENDER_PHONE = os.getenv("SMS_SENDER_PHONE", "01150878357")


_LAST_EMAIL_ERROR = ""


def _send_email_otp(to_email: str, code: str) -> bool:
    global _LAST_EMAIL_ERROR
    _LAST_EMAIL_ERROR = ""
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=True)
    except Exception:
        pass
    sender_email = os.getenv("SMTP_EMAIL", OTP_SENDER_EMAIL).strip()
    smtp_pass = os.getenv("SMTP_PASSWORD", "").strip()
    if not smtp_pass:
        _LAST_EMAIL_ERROR = "SMTP_PASSWORD غير موجود في .env"
        print(f"📧 [OTP] {_LAST_EMAIL_ERROR}")
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = "كود تأكيد البريد الإلكتروني — منظومة التنقل الذكي"
        msg["From"] = f"Egypt IMERS <{sender_email}>"
        msg["To"] = to_email
        msg.set_content(
            f"مرحباً بك في منظومة التنقل الذكي والاستجابة للطوارئ.\n\n"
            f"كود تأكيد البريد الإلكتروني الخاص بك هو: {code}\n"
            f"صالح لمدة 10 دقائق.\n"
        )
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(sender_email, smtp_pass)
            server.send_message(msg)
        print(f"✅ تم إرسال كود البريد بنجاح إلى {to_email}")
        return True
    except Exception as e:
        _LAST_EMAIL_ERROR = str(e)
        print(f"⚠️ فشل إرسال الإيميل عبر Gmail SMTP: {e}")
        return False


def _format_eg_whatsapp(phone: str) -> str:
    p = phone.strip().replace("+", "").replace(" ", "")
    if p.startswith("0") and len(p) == 11:
        return "2" + p  # 01012345678 -> 201012345678
    return p


def _send_phone_otp(to_phone: str, code: str) -> bool:
    """إرسال كود التأكيد عبر واتساب (UltraMsg / Meta Cloud API / Webhook)."""
    msg_text = f"كود تأكيد رقم الهاتف في منظومة النقل الذكي: {code}\nصالح لمدة 10 دقائق."
    wa_to = _format_eg_whatsapp(to_phone)

    # 1. UltraMsg WhatsApp API
    ultramsg_id = os.getenv("ULTRAMSG_INSTANCE_ID", "").strip()
    ultramsg_tok = os.getenv("ULTRAMSG_TOKEN", "").strip()
    if ultramsg_id and ultramsg_tok:
        try:
            url = f"https://api.ultramsg.com/{ultramsg_id}/messages/chat"
            payload = urllib.parse.urlencode({
                "token": ultramsg_tok,
                "to": wa_to,
                "body": msg_text,
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "User-Agent": "Mozilla/5.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                res_data = json.loads(r.read().decode("utf-8"))
                if res_data.get("sent") in ("true", True) or res_data.get("id"):
                    return True
                print(f"⚠️ UltraMsg response: {res_data}")
        except Exception as e:
            print(f"⚠️ فشل إرسال واتساب عبر UltraMsg: {e}")
            return False

    # 2. Meta WhatsApp Cloud API
    wa_token = os.getenv("WHATSAPP_TOKEN", "").strip()
    wa_phone_id = os.getenv("WHATSAPP_PHONE_ID", "").strip()
    if wa_token and wa_phone_id:
        try:
            url = f"https://graph.facebook.com/v19.0/{wa_phone_id}/messages"
            payload = json.dumps({
                "messaging_product": "whatsapp",
                "to": wa_to,
                "type": "text",
                "text": {"body": msg_text},
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {wa_token}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10):
                return True
        except Exception as e:
            print(f"⚠️ فشل إرسال واتساب عبر Meta API: {e}")
            return False

    # 3. Generic Webhook
    webhook_url = os.getenv("SMS_WEBHOOK_URL", "").strip()
    if webhook_url:
        try:
            payload = json.dumps({
                "from": OTP_SENDER_PHONE,
                "to": wa_to,
                "phone": to_phone,
                "message": msg_text,
            }).encode("utf-8")
            req = urllib.request.Request(webhook_url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=8):
                return True
        except Exception as e:
            print(f"⚠️ فشل إرسال رسالة عبر Webhook: {e}")
            return False

    print(f"📱 [OTP] بوابة الواتساب غير مفعلة في .env (المرسل: {OTP_SENDER_PHONE} -> {to_phone})")
    return False


@app.post("/auth/send-otp")
def send_registration_otp(req: schemas_db.SendOtpRequest, db: Session = Depends(get_db)):
    """إرسال كود تأكيد للبريد الإلكتروني ورقم الهاتف قبل إنشاء الحساب."""
    email = req.email.strip().lower()
    phone = req.phone.strip()

    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=400, detail="البريد الإلكتروني غير صحيح")
    if not re.fullmatch(r"01[0125]\d{8}", phone):
        raise HTTPException(status_code=400, detail="رقم الهاتف المصري غير صحيح (يجب أن يكون 11 رقم يبدأ بـ 01)")

    if db.query(models_db.User).filter(models_db.User.email == email).first():
        raise HTTPException(status_code=400, detail="البريد الإلكتروني مسجل مسبقاً")
    if db.query(models_db.User).filter(models_db.User.phone == phone).first():
        raise HTTPException(status_code=400, detail="رقم الهاتف مسجل مسبقاً")

    email_otp = f"{random.randint(100000, 999999)}"
    phone_otp = f"{random.randint(100000, 999999)}"
    _PENDING_OTPS[f"{email}|{phone}"] = {
        "email_otp": email_otp,
        "phone_otp": phone_otp,
        "expires_at": time.time() + 600,
    }

    email_live = _send_email_otp(email, email_otp)
    phone_live = _send_phone_otp(phone, phone_otp)

    if not email_live:
        _PENDING_OTPS.pop(f"{email}|{phone}", None)
        raise HTTPException(
            status_code=503,
            detail=f"تعذر إرسال كود البريد الإلكتروني: {_LAST_EMAIL_ERROR or 'تحقق من SMTP_PASSWORD في .env'}"
        )
    if not phone_live:
        _PENDING_OTPS.pop(f"{email}|{phone}", None)
        raise HTTPException(
            status_code=503,
            detail="تعذر إرسال كود الواتساب: يرجى إضافة بيانات UltraMsg (ULTRAMSG_INSTANCE_ID و ULTRAMSG_TOKEN) في ملف .env"
        )

    return {
        "status": "sent",
        "message": "تم إرسال كود التأكيد إلى بريدك الإلكتروني ورقم هاتفك."
    }


@app.post("/auth/register", response_model=schemas_db.TokenResponse)
def register_user(req: schemas_db.UserRegisterRequest, db: Session = Depends(get_db)):
    """تسجيل حساب جديد لسائق بعد التحقق من الرقم القومي وكود تأكيد الإيميل والهاتف."""
    email = req.email.strip().lower()
    phone = req.phone.strip()
    nid = req.national_id.strip()

    if not re.fullmatch(r"\d{14}", nid):
        raise HTTPException(status_code=400, detail="الرقم القومي إجباري ويجب أن يتكون من 14 رقماً")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=400, detail="البريد الإلكتروني غير صحيح")
    if not re.fullmatch(r"01[0125]\d{8}", phone):
        raise HTTPException(status_code=400, detail="رقم الهاتف غير صحيح")

    # التحقق من أكواد التأكيد (OTP)
    otp_key = f"{email}|{phone}"
    otp_entry = _PENDING_OTPS.get(otp_key)
    if not otp_entry or time.time() > otp_entry["expires_at"]:
        raise HTTPException(status_code=400, detail="انتهت صلاحية كود التأكيد أو لم يتم طلبه بعد. اطلب كود جديد.")
    if req.email_otp.strip() != otp_entry["email_otp"]:
        raise HTTPException(status_code=400, detail="كود تأكيد البريد الإلكتروني غير صحيح")
    if req.phone_otp.strip() != otp_entry["phone_otp"]:
        raise HTTPException(status_code=400, detail="كود تأكيد رقم الهاتف غير صحيح")

    # Check if username, email or phone exists
    if db.query(models_db.User).filter(models_db.User.username == req.username).first():
        raise HTTPException(status_code=400, detail="اسم المستخدم مسجل مسبقاً")
    if db.query(models_db.User).filter(models_db.User.phone == phone).first():
        raise HTTPException(status_code=400, detail="رقم الهاتف مسجل مسبقاً")
    if db.query(models_db.User).filter(models_db.User.email == email).first():
        raise HTTPException(status_code=400, detail="البريد الإلكتروني مسجل مسبقاً")

    _PENDING_OTPS.pop(otp_key, None)

    role = (req.role or "DRIVER").upper()
    user = models_db.User(
        username=req.username,
        email=email,
        phone=phone,
        password_hash=auth.hash_password(req.password),
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # If role is DRIVER, automatically create Driver Profile with Medical ID
    full_name = req.full_name or req.username
    if role == "DRIVER":
        profile = models_db.DriverProfile(
            user_id=user.id,
            full_name=full_name,
            national_id=nid,
            driver_phone=phone,
            emergency_contact_phone=phone,
            blood_type=req.blood_type or "O+",
            chronic_conditions=req.chronic_conditions or "لا يوجد",
            allergies=req.allergies or "لا يوجد",
            medical_notes=req.medical_notes or "",
        )
        db.add(profile)
        db.commit()

    token = auth.create_access_token({"sub": user.username, "role": user.role, "id": user.id})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "full_name": full_name,
    }


@app.post("/auth/login", response_model=schemas_db.TokenResponse)
def login_user(req: schemas_db.UserLoginRequest, db: Session = Depends(get_db)):
    """تسجيل الدخول والتحقق من كلمة السر وإرجاع صلاحية الدور."""
    user = db.query(models_db.User).filter(models_db.User.username == req.username).first()
    if not user or not auth.verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="اسم المستخدم أو كلمة المرور غير صحيحة")

    user.last_login = datetime.utcnow()
    db.commit()

    full_name = user.username
    if user.driver_profile:
        full_name = user.driver_profile.full_name
    elif user.najda_unit:
        full_name = user.najda_unit.unit_name
    elif user.hospital:
        full_name = user.hospital.hospital_name
    elif user.ambulance_unit:
        full_name = f"إسعاف {user.ambulance_unit.unit_code} — {user.ambulance_unit.driver_name}"
    elif user.role == "ADMIN":
        full_name = "الإدارة المركزية (المدير العام)"

    token = auth.create_access_token({"sub": user.username, "role": user.role, "id": user.id})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "full_name": full_name,
    }


@app.get("/auth/me")
def get_current_user_profile(user: models_db.User = Depends(auth.require_auth), db: Session = Depends(get_db)):
    """جلب بيانات الحساب الحالي وصلاحياته والملف المرتبط به."""
    full_name = user.username
    if user.driver_profile:
        full_name = user.driver_profile.full_name
    elif user.najda_unit:
        full_name = user.najda_unit.unit_name
    elif user.hospital:
        full_name = user.hospital.hospital_name
    elif user.ambulance_unit:
        full_name = f"إسعاف {user.ambulance_unit.unit_code} — {user.ambulance_unit.driver_name}"
    elif user.role == "ADMIN":
        full_name = "الإدارة المركزية (المدير العام)"

    data = {
        "id": user.id,
        "username": user.username,
        "phone": user.phone,
        "email": user.email,
        "role": user.role,
        "full_name": full_name,
        "is_active": user.is_active,
        "created_at": _to_utc_iso(user.created_at),
    }
    if user.driver_profile:
        dp = user.driver_profile
        data["driver_profile"] = {
            "driver_id": dp.id,
            "full_name": dp.full_name,
            "national_id": dp.national_id,
            "blood_type": dp.blood_type,
            "chronic_conditions": dp.chronic_conditions,
            "allergies": dp.allergies,
            "medical_notes": dp.medical_notes,
            "safety_rating_score": dp.safety_rating_score,
            "total_trips": dp.total_trips_count,
            "total_km": dp.total_kilometers_driven,
        }
    if user.najda_unit:
        nu = user.najda_unit
        data["najda_unit"] = {
            "unit_id": nu.id,
            "unit_name": nu.unit_name,
            "department_type": nu.department_type,
            "city": nu.city,
            "district": nu.district,
            "latitude": nu.latitude,
            "longitude": nu.longitude,
            "coverage_radius_km": nu.coverage_radius_km,
            "hotline_number": nu.hotline_number,
            "direct_phone": nu.direct_phone,
            "available_patrols_count": nu.available_patrols_count,
        }
    if user.hospital:
        hp = user.hospital
        occupied_beds = db.query(models_db.AccidentRecord).filter(
            models_db.AccidentRecord.destination_hospital_id == hp.id,
            models_db.AccidentRecord.status == "Resolved"
        ).count()
        data["hospital"] = {
            "hospital_id": hp.id,
            "hospital_name": hp.hospital_name,
            "city": hp.city,
            "district": hp.district,
            "latitude": hp.latitude,
            "longitude": hp.longitude,
            "emergency_phone": hp.emergency_phone,
            "ambulance_direct_phone": hp.ambulance_direct_phone,
            "available_emergency_beds": hp.available_emergency_beds,
            "occupied_emergency_beds": occupied_beds,
            "has_blood_bank": hp.has_blood_bank,
            "has_icu": hp.has_icu,
            "is_accepting_emergencies": hp.is_accepting_emergencies,
        }
    if user.ambulance_unit:
        amb = user.ambulance_unit
        data["ambulance"] = {
            "ambulance_id": amb.id,
            "unit_code": amb.unit_code,
            "driver_name": amb.driver_name,
            "phone": amb.phone,
            "city": amb.city,
            "latitude": amb.latitude,
            "longitude": amb.longitude,
            "status": amb.status,
            "assigned_accident_id": amb.assigned_accident_id,
        }
    return data


# ============================================================
# Accident Records Endpoints (سجلات الحوادث)
# ============================================================
@app.get("/accidents/public-active")
def get_public_active_accidents(db: Session = Depends(get_db)):
    """إرجاع مناطق الحوادث النشطة فقط (بدون بيانات شخصية) لتظليلها على الخريطة أمام الجميع حتى فض الحادث."""
    records = (
        db.query(models_db.AccidentRecord)
        .filter(models_db.AccidentRecord.status.notin_(["Resolved", "Discharged"]))
        .order_by(models_db.AccidentRecord.created_at.desc())
        .limit(40)
        .all()
    )
    return [{
        "id": r.id,
        "incident_code": r.incident_code,
        "location_name": r.location_name,
        "city": r.city,
        "latitude": r.latitude,
        "longitude": r.longitude,
        "incident_type": r.incident_type,
        "severity_level": r.severity_level,
        "status": r.status,
        "radius_meters": 500 if str(r.severity_level or "").lower() in ("critical", "severe") else 350,
        "created_at": _to_utc_iso(r.created_at),
    } for r in records if r.latitude is not None and r.longitude is not None]


@app.get("/accidents")
def get_accident_records(
    city: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    najda_unit_id: Optional[int] = None,
    hospital_id: Optional[int] = None,
    limit: int = 50,
    user: models_db.User = Depends(auth.require_auth),
    db: Session = Depends(get_db)
):
    """عرض سجلات الحوادث مع إمكانية التصفية بالمدينة، درجة الخطورة، الحالة، ووحدة النجدة أو المستشفى."""
    query = db.query(models_db.AccidentRecord)
    if city:
        query = query.filter(models_db.AccidentRecord.city == city)
    if severity:
        query = query.filter(models_db.AccidentRecord.severity_level == severity)
    if najda_unit_id:
        query = query.filter(models_db.AccidentRecord.assigned_najda_unit_id == najda_unit_id)
    if hospital_id:
        query = query.filter(models_db.AccidentRecord.destination_hospital_id == hospital_id)
    if status:
        if status.lower() in ["active", "open", "نشط"]:
            query = query.filter(models_db.AccidentRecord.status.notin_(["Resolved", "Discharged"]))
        elif status.lower() in ["resolved", "محلول"]:
            query = query.filter(models_db.AccidentRecord.status.in_(["Resolved", "Discharged"]))
        else:
            query = query.filter(models_db.AccidentRecord.status == status)

    records = query.order_by(models_db.AccidentRecord.created_at.desc()).limit(limit).all()

    result = []
    for r in records:
        b_type = "غير محدد"
        if r.investigation_notes and "فصيلة الدم:" in r.investigation_notes:
            try:
                b_type = r.investigation_notes.split("فصيلة الدم:")[1].split("\n")[0].split("،")[0].strip()
            except Exception:
                pass
        created_str = _to_utc_iso(r.created_at)

        assigned_amb = db.query(models_db.AmbulanceUnit).filter(models_db.AmbulanceUnit.assigned_accident_id == r.id).first()
        drv_veh = None
        if r.driver and r.driver.vehicles:
            v = r.driver.vehicles[0]
            drv_veh = {
                "plate_number": v.plate_number,
                "make": v.make,
                "model": v.model,
                "model_year": v.model_year,
                "color": v.color,
            }

        result.append({
            "id": r.id,
            "incident_code": r.incident_code,
            "location_name": r.location_name,
            "location_description": r.location_name,
            "road_name": r.road_name,
            "city": r.city,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "lat": r.latitude,
            "lon": r.longitude,
            "incident_type": r.incident_type,
            "accident_type": r.incident_type,
            "severity_level": r.severity_level,
            "severity": r.severity_level,
            "risk_score": r.risk_score,
            "casualties_count": r.casualties_count,
            "fatalities_count": r.fatalities_count,
            "vehicles_involved_count": r.vehicles_involved_count,
            "primary_cause": r.primary_cause,
            "adas_driver_status": r.adas_driver_status,
            "weather_condition": r.weather_condition,
            "status": r.status,
            "incident_date": str(r.incident_date) if r.incident_date else None,
            "incident_time": str(r.incident_time) if r.incident_time else None,
            "created_at": created_str,
            "accident_datetime": created_str,
            "snapshot_url": r.snapshot_url,
            "investigation_notes": r.investigation_notes,
            "blood_type": b_type,
            "assigned_najda_unit_id": r.assigned_najda_unit_id,
            "destination_hospital_id": r.destination_hospital_id,
            "hospital_name": r.hospital.hospital_name if r.hospital else None,
            "hospital_latitude": r.hospital.latitude if r.hospital else None,
            "hospital_longitude": r.hospital.longitude if r.hospital else None,
            "najda_unit_name": r.najda_unit.unit_name if r.najda_unit else None,
            "assigned_ambulance_id": assigned_amb.id if assigned_amb else None,
            "ambulance": {
                "id": assigned_amb.id,
                "unit_code": assigned_amb.unit_code,
                "status": assigned_amb.status,
                "latitude": assigned_amb.latitude,
                "longitude": assigned_amb.longitude,
            } if assigned_amb else None,
            "vehicle": drv_veh,
        })
    return result


@app.post("/accidents/{accident_id}/dispatch-patrol")
def dispatch_patrol_to_accident(
    accident_id: int,
    user: models_db.User = Depends(auth.require_role(["NAJDA", "ADMIN"])),
    db: Session = Depends(get_db)
):
    rec = db.query(models_db.AccidentRecord).filter(models_db.AccidentRecord.id == accident_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Accident record not found")
    rec.status = "Dispatched"
    db.commit()
    notify_ws("ACCIDENT_UPDATE", {"accident_id": rec.id, "status": rec.status})
    return {"status": "success", "message": f"تم إيفاد دورية للحادث #{accident_id}"}


@app.post("/accidents/{accident_id}/resolve")
def resolve_accident(
    accident_id: int,
    user: models_db.User = Depends(auth.require_role(["NAJDA", "ADMIN"])),
    db: Session = Depends(get_db)
):
    rec = db.query(models_db.AccidentRecord).filter(models_db.AccidentRecord.id == accident_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Accident record not found")
    rec.status = "Resolved"
    rec.resolved_at = datetime.utcnow()
    db.commit()
    notify_ws("ACCIDENT_UPDATE", {"accident_id": rec.id, "status": rec.status})
    return {"status": "success", "message": f"تم إغلاق البلاغ #{accident_id}"}


@app.post("/accidents")
def create_accident_record(rec: schemas_db.AccidentRecordCreate, db: Session = Depends(get_db)):
    """تسجيل حادث جديد في قاعدة البيانات المركزية."""
    code = f"ACC-{int(datetime.utcnow().timestamp())}"
    new_acc = models_db.AccidentRecord(
        incident_code=code,
        location_name=rec.location_name,
        road_name=rec.road_name,
        city=rec.city,
        latitude=rec.latitude,
        longitude=rec.longitude,
        incident_type=rec.incident_type,
        severity_level=rec.severity_level,
        risk_score=rec.risk_score or 50.0,
        casualties_count=rec.casualties_count,
        fatalities_count=rec.fatalities_count,
        vehicles_involved_count=rec.vehicles_involved_count,
        primary_cause=rec.primary_cause,
        adas_driver_status=rec.adas_driver_status,
        ear_value=rec.ear_value,
        mar_value=rec.mar_value,
        weather_condition=rec.weather_condition,
        temperature_c=rec.temperature_c,
        estimated_speed_at_impact=rec.estimated_speed_at_impact,
        snapshot_url=rec.snapshot_url,
        investigation_notes=rec.investigation_notes,
        driver_id=rec.driver_id,
        assigned_najda_unit_id=rec.assigned_najda_unit_id,
        destination_hospital_id=rec.destination_hospital_id,
        status="Open",
    )
    db.add(new_acc)
    db.commit()
    db.refresh(new_acc)
    return {"status": "created", "incident_code": code, "id": new_acc.id}


@app.get("/accidents/statistics")
def get_accident_statistics(db: Session = Depends(get_db)):
    """إحصائيات وتحليلات الحوادث الشاملة لغرفة العمليات والأدمن."""
    all_acc = db.query(models_db.AccidentRecord).all()
    total = len(all_acc)

    severity_counts = Counter()
    cause_counts = Counter()
    city_counts = Counter()
    total_casualties = 0
    total_fatalities = 0

    for a in all_acc:
        severity_counts[a.severity_level] += 1
        cause_counts[a.primary_cause] += 1
        city_counts[a.city] += 1
        total_casualties += a.casualties_count or 0
        total_fatalities += a.fatalities_count or 0

    active_count = sum(1 for a in all_acc if a.status != "Resolved")
    return {
        "total": total,
        "total_accidents": total,
        "active": active_count,
        "active_accidents": active_count,
        "total_casualties": total_casualties,
        "total_fatalities": total_fatalities,
        "by_severity": dict(severity_counts),
        "top_causes": dict(cause_counts.most_common(5)),
        "by_city": dict(city_counts),
    }


# ============================================================
# Najda Units, Hospitals & Admin Overview Endpoints
# ============================================================
@app.get("/najda/units")
def get_najda_units(city: Optional[str] = None, db: Session = Depends(get_db)):
    """قائمة وحدات النجدة ونقاط المرور الميدانية."""
    q = db.query(models_db.NajdaUnit)
    if city:
        q = q.filter(models_db.NajdaUnit.city == city)
    units = q.all()
    return [{
        "id": u.id,
        "unit_name": u.unit_name,
        "department_type": u.department_type,
        "city": u.city,
        "district": u.district,
        "latitude": u.latitude,
        "longitude": u.longitude,
        "hotline_number": u.hotline_number,
        "direct_phone": u.direct_phone,
        "is_on_duty": u.is_on_duty,
        "available_patrols_count": u.available_patrols_count,
    } for u in units]


@app.get("/hospitals")
def get_hospitals(city: Optional[str] = None, db: Session = Depends(get_db)):
    """قائمة المستشفيات ومراكز الطوارئ المعتمدة مع سعة الأسرّة."""
    q = db.query(models_db.Hospital)
    if city:
        q = q.filter(models_db.Hospital.city == city)
    hosps = q.all()
    return [{
        "id": h.id,
        "hospital_name": h.hospital_name,
        "city": h.city,
        "district": h.district,
        "latitude": h.latitude,
        "longitude": h.longitude,
        "emergency_phone": h.emergency_phone,
        "ambulance_direct_phone": h.ambulance_direct_phone,
        "trauma_level": h.trauma_level,
        "available_emergency_beds": h.available_emergency_beds,
        "has_blood_bank": h.has_blood_bank,
        "has_icu": h.has_icu,
        "is_accepting_emergencies": h.is_accepting_emergencies,
    } for h in hosps]


class HospitalReadinessUpdate(BaseModel):
    hospital_id: Optional[int] = None
    available_emergency_beds: Optional[int] = None
    has_icu: Optional[bool] = None
    has_blood_bank: Optional[bool] = None
    is_accepting_emergencies: Optional[bool] = None


@app.patch("/hospitals/me/readiness")
def update_hospital_readiness(
    payload: HospitalReadinessUpdate,
    user: models_db.User = Depends(auth.require_auth),
    db: Session = Depends(get_db)
):
    """تحديث جاهزية المستشفى (عدد الأسرّة، الرعاية المركزة، بنك الدم، وحالة الاستقبال)."""
    if user.role not in ("HOSPITAL", "ADMIN"):
        raise HTTPException(status_code=403, detail="غير مصرح لتعديل جاهزية المستشفى")

    hosp = user.hospital
    if not hosp and user.role == "ADMIN" and payload.hospital_id:
        hosp = db.query(models_db.Hospital).filter(models_db.Hospital.id == payload.hospital_id).first()
    if not hosp and user.role == "ADMIN":
        hosp = db.query(models_db.Hospital).first()
    if not hosp:
        raise HTTPException(status_code=404, detail="لم يتم العثور على المستشفى")

    if payload.available_emergency_beds is not None:
        hosp.available_emergency_beds = max(0, payload.available_emergency_beds)
    if payload.has_icu is not None:
        hosp.has_icu = payload.has_icu
    if payload.has_blood_bank is not None:
        hosp.has_blood_bank = payload.has_blood_bank
    if payload.is_accepting_emergencies is not None:
        hosp.is_accepting_emergencies = payload.is_accepting_emergencies

    db.commit()
    db.refresh(hosp)
    return {
        "status": "updated",
        "hospital_id": hosp.id,
        "hospital_name": hosp.hospital_name,
        "available_emergency_beds": hosp.available_emergency_beds,
        "has_icu": hosp.has_icu,
        "has_blood_bank": hosp.has_blood_bank,
        "is_accepting_emergencies": hosp.is_accepting_emergencies,
    }


class HospitalActionRequest(BaseModel):
    action: str  # "acknowledge" | "admit" | "transfer"
    notes: Optional[str] = None


@app.post("/accidents/{accident_id}/hospital-action")
def hospital_case_action(
    accident_id: int,
    payload: HospitalActionRequest,
    user: models_db.User = Depends(auth.require_auth),
    db: Session = Depends(get_db)
):
    """إجراءات المستشفى على الحالة الواردة: تأكيد الجاهزية، إتمام الاستقبال، أو التحويل لمستشفى بديل."""
    if user.role not in ("HOSPITAL", "ADMIN"):
        raise HTTPException(status_code=403, detail="غير مصرح بتنفيذ إجراء المستشفى")

    rec = db.query(models_db.AccidentRecord).filter(models_db.AccidentRecord.id == accident_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="الحادث غير موجود")

    hosp = user.hospital
    if not hosp and rec.destination_hospital_id:
        hosp = db.query(models_db.Hospital).filter(models_db.Hospital.id == rec.destination_hospital_id).first()

    action = payload.action.lower().strip()
    now_label = datetime.now().strftime("%H:%M")

    if action == "acknowledge":
        rec.status = "Hospital Ready"
        rec.investigation_notes = (rec.investigation_notes or "") + f"\n🏥 [{now_label}] تم تأكيد جاهزية غرفة الطوارئ ({hosp.hospital_name if hosp else 'المستشفى'})."
        db.commit()
        notify_ws("ACCIDENT_UPDATE", {"accident_id": rec.id, "status": rec.status})
        return {"status": "success", "new_status": rec.status, "message": "تم تأكيد جاهزية الطوارئ لاستقبال المصاب"}

    elif action == "admit":
        rec.status = "Resolved"
        rec.resolved_at = datetime.utcnow()
        rec.investigation_notes = (rec.investigation_notes or "") + f"\n✅ [{now_label}] تم دخول المصاب وتلقي الرعاية الطبية في {hosp.hospital_name if hosp else 'المستشفى'}."
        if hosp and (hosp.available_emergency_beds or 0) > 0:
            hosp.available_emergency_beds -= 1
        db.commit()
        notify_ws("ACCIDENT_UPDATE", {"accident_id": rec.id, "status": rec.status})
        occupied = db.query(models_db.AccidentRecord).filter(
            models_db.AccidentRecord.destination_hospital_id == hosp.id,
            models_db.AccidentRecord.status == "Resolved"
        ).count() if hosp else 0
        return {
            "status": "success",
            "new_status": rec.status,
            "available_emergency_beds": hosp.available_emergency_beds if hosp else None,
            "occupied_emergency_beds": occupied,
            "message": "تم تسجيل دخول المصاب وحجز سرير طوارئ بنجاح"
        }

    elif action == "discharge":
        if rec.status == "Discharged":
            return {"status": "success", "new_status": rec.status, "message": "تم تسجيل خروج المريض مسبقاً"}
        rec.status = "Discharged"
        rec.investigation_notes = (rec.investigation_notes or "") + f"\n🚪 [{now_label}] تم خروج المريض وإخلاء سرير الطوارئ في {hosp.hospital_name if hosp else 'المستشفى'}."
        if hosp:
            hosp.available_emergency_beds = (hosp.available_emergency_beds or 0) + 1
        db.commit()
        notify_ws("ACCIDENT_UPDATE", {"accident_id": rec.id, "status": rec.status})
        occupied = db.query(models_db.AccidentRecord).filter(
            models_db.AccidentRecord.destination_hospital_id == hosp.id,
            models_db.AccidentRecord.status == "Resolved"
        ).count() if hosp else 0
        return {
            "status": "success",
            "new_status": rec.status,
            "available_emergency_beds": hosp.available_emergency_beds if hosp else None,
            "occupied_emergency_beds": occupied,
            "message": "تم تسجيل خروج المريض وإخلاء السرير بنجاح"
        }

    elif action == "transfer":
        current_id = hosp.id if hosp else rec.destination_hospital_id
        candidates = db.query(models_db.Hospital).filter(models_db.Hospital.id != current_id).all()
        avail = [h for h in candidates if (h.is_accepting_emergencies is not False) and (h.available_emergency_beds or 0) > 0]
        pool = avail if avail else candidates

        best_hosp = None
        best_dist = float("inf")
        if rec.latitude is not None and rec.longitude is not None:
            for h in pool:
                if h.latitude is not None and h.longitude is not None:
                    d = _haversine_distance_km(rec.latitude, rec.longitude, h.latitude, h.longitude)
                    if d < best_dist:
                        best_dist = d
                        best_hosp = h
        elif pool:
            best_hosp = pool[0]

        if not best_hosp:
            raise HTTPException(status_code=400, detail="لا يوجد مستشفى بديل متاح للتحويل حالياً")

        old_name = hosp.hospital_name if hosp else "المستشفى الحالي"
        rec.destination_hospital_id = best_hosp.id
        rec.status = "Transferred"
        rec.investigation_notes = (rec.investigation_notes or "") + f"\n🔄 [{now_label}] تم تحويل الحالة من ({old_name}) إلى ({best_hosp.hospital_name}) لعدم توفر سعة."
        db.commit()
        return {
            "status": "success",
            "new_status": rec.status,
            "new_hospital_id": best_hosp.id,
            "new_hospital_name": best_hosp.hospital_name,
            "message": f"تم تحويل الحالة إلى {best_hosp.hospital_name} بنجاح"
        }

    raise HTTPException(status_code=400, detail="إجراء غير معروف")


@app.get("/admin/overview")
def get_admin_system_overview(
    user: models_db.User = Depends(auth.require_role(["ADMIN"])),
    db: Session = Depends(get_db)
):
    """لوحة القيادة المركزية لمدير النظام (God View Overview)."""
    return {
        "platform_title": "Egypt Intelligent Mobility & Emergency Grid",
        "total_registered_users": db.query(models_db.User).count(),
        "total_drivers": db.query(models_db.DriverProfile).count(),
        "total_najda_units": db.query(models_db.NajdaUnit).count(),
        "total_hospitals": db.query(models_db.Hospital).count(),
        "total_ambulances": db.query(models_db.AmbulanceUnit).count(),
        "total_vehicles": db.query(models_db.Vehicle).count(),
        "total_trips": db.query(models_db.Trip).count(),
        "total_accidents_recorded": db.query(models_db.AccidentRecord).count(),
        "total_emergency_dispatches": db.query(models_db.EmergencyDispatch).count(),
        "active_patrols_online": sum(u.available_patrols_count for u in db.query(models_db.NajdaUnit).all()),
        "available_hospital_beds": sum(h.available_emergency_beds for h in db.query(models_db.Hospital).all()),
    }


@app.post("/admin/create-account")
def admin_create_entity_account(
    req: schemas_db.AdminCreateAccountRequest,
    user: models_db.User = Depends(auth.require_auth),
    db: Session = Depends(get_db),
):
    """إنشاء حساب وحدة نجدة أو مستشفى أو سيارة إسعاف مع ربط الموقع الجغرافي بواسطة الأدمن."""
    if (user.role or "").upper() != "ADMIN":
        raise HTTPException(status_code=403, detail="غير مصرح — هذه العملية متاحة لمدير النظام فقط")

    role = (req.role or "").upper()
    if role not in ("NAJDA", "HOSPITAL", "AMBULANCE"):
        raise HTTPException(status_code=400, detail="نوع الحساب يجب أن يكون NAJDA أو HOSPITAL أو AMBULANCE")

    username = req.username.strip()
    phone = req.phone.strip()
    email = req.email.strip().lower() if req.email and req.email.strip() else None

    if len(username) < 3 or " " in username:
        raise HTTPException(status_code=400, detail="اسم المستخدم يجب أن يكون 3 أحرف على الأقل وبدون مسافات")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="كلمة المرور يجب أن تكون 6 أحرف على الأقل")
    if db.query(models_db.User).filter(models_db.User.username == username).first():
        raise HTTPException(status_code=400, detail="اسم المستخدم مسجل مسبقاً")
    if db.query(models_db.User).filter(models_db.User.phone == phone).first():
        raise HTTPException(status_code=400, detail="رقم الهاتف مسجل مسبقاً")
    if email and db.query(models_db.User).filter(models_db.User.email == email).first():
        raise HTTPException(status_code=400, detail="البريد الإلكتروني مسجل مسبقاً")

    amb_code = None
    if role == "AMBULANCE":
        amb_code = (req.unit_code or "").strip().upper()
        if not amb_code:
            cnt = db.query(models_db.AmbulanceUnit).count() + 101
            amb_code = f"AMB-EG-{cnt}"
        if db.query(models_db.AmbulanceUnit).filter(models_db.AmbulanceUnit.unit_code == amb_code).first():
            raise HTTPException(status_code=400, detail=f"كود سيارة الإسعاف ({amb_code}) مسجل مسبقاً")

    new_user = models_db.User(
        username=username,
        email=email,
        phone=phone,
        password_hash=auth.hash_password(req.password),
        role=role,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    district_val = (req.district or "المركز").strip() or "المركز"
    if role == "NAJDA":
        entity = models_db.NajdaUnit(
            user_id=new_user.id,
            unit_name=req.entity_name.strip(),
            department_type=req.department_type or "نجدة",
            city=req.city.strip(),
            district=district_val,
            latitude=req.latitude,
            longitude=req.longitude,
            coverage_radius_km=req.coverage_radius_km or 25.0,
            hotline_number="122",
            direct_phone=phone,
            is_on_duty=True,
            available_patrols_count=req.available_patrols_count or 5,
        )
    elif role == "HOSPITAL":
        entity = models_db.Hospital(
            user_id=new_user.id,
            hospital_name=req.entity_name.strip(),
            city=req.city.strip(),
            district=district_val,
            latitude=req.latitude,
            longitude=req.longitude,
            emergency_phone=phone,
            ambulance_direct_phone="123",
            trauma_level=req.trauma_level or 1,
            available_emergency_beds=req.available_emergency_beds or 15,
            has_blood_bank=bool(req.has_blood_bank),
            has_icu=bool(req.has_icu),
            is_accepting_emergencies=True,
        )
    else:
        entity = models_db.AmbulanceUnit(
            user_id=new_user.id,
            unit_code=amb_code,
            driver_name=(req.driver_name or req.entity_name).strip(),
            phone=phone,
            city=req.city.strip(),
            latitude=req.latitude,
            longitude=req.longitude,
            status="AVAILABLE",
            updated_at=datetime.utcnow(),
        )

    db.add(entity)
    db.commit()
    db.refresh(entity)

    if role == "AMBULANCE":
        notify_ws("AMBULANCE_ADDED", {
            "ambulance_id": entity.id,
            "unit_code": entity.unit_code,
            "city": entity.city,
        })

    return {
        "status": "created",
        "user_id": new_user.id,
        "username": new_user.username,
        "role": new_user.role,
        "entity_id": entity.id,
        "entity_name": req.entity_name.strip() if role != "AMBULANCE" else f"{entity.unit_code} — {entity.driver_name}",
        "unit_code": amb_code,
        "latitude": req.latitude,
        "longitude": req.longitude,
    }


# ============================================================
# Phase 2: Driver Vehicle & Trips (SQLite Persistence)
# ============================================================
class VehicleUpdateRequest(BaseModel):
    plate_number: str
    make: str
    model: str
    model_year: int
    color: str
    registration_city: str = "القاهرة"


@app.get("/driver/vehicle")
def get_driver_vehicle(user: models_db.User = Depends(auth.require_auth), db: Session = Depends(get_db)):
    if not user.driver_profile:
        return {"vehicle": None}
    v = db.query(models_db.Vehicle).filter(models_db.Vehicle.driver_id == user.driver_profile.id).first()
    if not v:
        return {"vehicle": None}
    return {
        "vehicle": {
            "id": v.id,
            "plate_number": v.plate_number,
            "make": v.make,
            "model": v.model,
            "model_year": v.model_year,
            "color": v.color,
            "registration_city": v.registration_city,
        }
    }


@app.put("/driver/vehicle")
def upsert_driver_vehicle(
    req: VehicleUpdateRequest,
    user: models_db.User = Depends(auth.require_auth),
    db: Session = Depends(get_db)
):
    if not user.driver_profile:
        raise HTTPException(status_code=403, detail="متاح لحسابات السائقين فقط")
    v = db.query(models_db.Vehicle).filter(models_db.Vehicle.driver_id == user.driver_profile.id).first()
    if v:
        v.plate_number = req.plate_number.strip()
        v.make = req.make.strip()
        v.model = req.model.strip()
        v.model_year = req.model_year
        v.color = req.color.strip()
        v.registration_city = req.registration_city.strip()
    else:
        v = models_db.Vehicle(
            driver_id=user.driver_profile.id,
            plate_number=req.plate_number.strip(),
            make=req.make.strip(),
            model=req.model.strip(),
            model_year=req.model_year,
            color=req.color.strip(),
            registration_city=req.registration_city.strip(),
        )
        db.add(v)
    db.commit()
    db.refresh(v)
    return {
        "status": "saved",
        "vehicle": {
            "id": v.id,
            "plate_number": v.plate_number,
            "make": v.make,
            "model": v.model,
            "model_year": v.model_year,
            "color": v.color,
            "registration_city": v.registration_city,
        }
    }


class TripStartRequest(BaseModel):
    start_location: str = "موقع الانطلاق"
    end_location: str = "الوجهة"
    start_lat: float = 30.05
    start_lon: float = 31.24
    end_lat: float = 30.05
    end_lon: float = 31.24


class TripEndRequest(BaseModel):
    trip_id: int
    distance_km: float = 0.0
    duration_minutes: int = 0
    trip_safety_score: int = 100
    drowsy_alerts_count: int = 0
    distraction_alerts_count: int = 0
    phone_usage_alerts_count: int = 0


@app.post("/trips/start")
def start_driver_trip(
    req: TripStartRequest,
    user: models_db.User = Depends(auth.require_auth),
    db: Session = Depends(get_db)
):
    dp = user.driver_profile or db.query(models_db.DriverProfile).first()
    if not dp:
        raise HTTPException(status_code=404, detail="لا يوجد ملف سائق")
    trip = models_db.Trip(
        driver_id=dp.id,
        start_location=req.start_location,
        end_location=req.end_location,
        start_lat=req.start_lat,
        start_lon=req.start_lon,
        end_lat=req.end_lat,
        end_lon=req.end_lon,
        started_at=datetime.utcnow(),
    )
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return {"status": "started", "trip_id": trip.id}


@app.post("/trips/end")
def end_driver_trip(
    req: TripEndRequest,
    user: models_db.User = Depends(auth.require_auth),
    db: Session = Depends(get_db)
):
    trip = db.query(models_db.Trip).filter(models_db.Trip.id == req.trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="الرحلة غير موجودة")
    trip.distance_km = req.distance_km
    trip.duration_minutes = req.duration_minutes
    trip.trip_safety_score = req.trip_safety_score
    trip.drowsy_alerts_count = req.drowsy_alerts_count
    trip.distraction_alerts_count = req.distraction_alerts_count
    trip.phone_usage_alerts_count = req.phone_usage_alerts_count
    trip.ended_at = datetime.utcnow()

    dp = db.query(models_db.DriverProfile).filter(models_db.DriverProfile.id == trip.driver_id).first()
    if dp:
        dp.total_trips_count = (dp.total_trips_count or 0) + 1
        dp.total_kilometers_driven = round((dp.total_kilometers_driven or 0.0) + req.distance_km, 2)
    db.commit()
    return {"status": "ended", "trip_id": trip.id}


@app.get("/trips/my")
def get_my_trips(
    limit: int = 50,
    user: models_db.User = Depends(auth.require_auth),
    db: Session = Depends(get_db)
):
    """جلب سجل رحلات السائق المحفوظة في قاعدة البيانات."""
    dp = user.driver_profile
    if not dp:
        return {"trips": []}
    rows = (
        db.query(models_db.Trip)
        .filter(models_db.Trip.driver_id == dp.id)
        .order_by(models_db.Trip.started_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "trips": [{
            "id": t.id,
            "from": t.start_location,
            "to": t.end_location,
            "distance_km": t.distance_km or 0.0,
            "duration_min": t.duration_minutes or 0,
            "score": t.trip_safety_score if t.trip_safety_score is not None else 100,
            "drowsy_fainting": t.drowsy_alerts_count or 0,
            "distracted_fatigued": t.distraction_alerts_count or 0,
            "phone": t.phone_usage_alerts_count or 0,
            "adas_alerts": (t.drowsy_alerts_count or 0) + (t.distraction_alerts_count or 0) + (t.phone_usage_alerts_count or 0),
            "started_at": _to_utc_iso(t.started_at),
            "ended_at": _to_utc_iso(t.ended_at),
            "arrived": t.ended_at is not None,
        } for t in rows]
    }


# ============================================================
# Phase 3: Driver Live SOS Status Tracking
# ============================================================
@app.get("/emergency/my-latest")
def get_driver_latest_sos(user: models_db.User = Depends(auth.require_auth), db: Session = Depends(get_db)):
    q = db.query(models_db.AccidentRecord)
    if user.driver_profile:
        drv_rec = q.filter(models_db.AccidentRecord.driver_id == user.driver_profile.id).order_by(models_db.AccidentRecord.created_at.desc()).first()
        rec = drv_rec or q.order_by(models_db.AccidentRecord.created_at.desc()).first()
    else:
        rec = q.order_by(models_db.AccidentRecord.created_at.desc()).first()

    if not rec:
        return {"active": False, "incident": None}

    amb = db.query(models_db.AmbulanceUnit).filter(models_db.AmbulanceUnit.assigned_accident_id == rec.id).first()
    return {
        "active": rec.status not in ("Resolved", "Discharged"),
        "incident": {
            "id": rec.id,
            "incident_code": rec.incident_code,
            "status": rec.status,
            "location_name": rec.location_name,
            "accident_datetime": _to_utc_iso(rec.created_at),
            "najda_unit_name": rec.najda_unit.unit_name if rec.najda_unit else None,
            "hospital_name": rec.hospital.hospital_name if rec.hospital else None,
            "ambulance": {
                "unit_code": amb.unit_code,
                "status": amb.status,
                "latitude": amb.latitude,
                "longitude": amb.longitude,
            } if amb else None,
        }
    }


# ============================================================
# Phase 4: Independent Ambulance Units & Live Tracking
# ============================================================
@app.get("/ambulances")
def get_ambulances(user: models_db.User = Depends(auth.require_auth), db: Session = Depends(get_db)):
    ambs = db.query(models_db.AmbulanceUnit).all()
    return [{
        "id": a.id,
        "unit_code": a.unit_code,
        "driver_name": a.driver_name,
        "phone": a.phone,
        "city": a.city,
        "latitude": a.latitude,
        "longitude": a.longitude,
        "status": a.status,
        "assigned_accident_id": a.assigned_accident_id,
        "updated_at": _to_utc_iso(a.updated_at),
    } for a in ambs]


class AmbulanceLocationUpdate(BaseModel):
    latitude: float
    longitude: float


@app.post("/ambulance/location")
def update_ambulance_location(
    payload: AmbulanceLocationUpdate,
    user: models_db.User = Depends(auth.require_role(["AMBULANCE", "ADMIN"])),
    db: Session = Depends(get_db)
):
    amb = user.ambulance_unit or db.query(models_db.AmbulanceUnit).first()
    if not amb:
        raise HTTPException(status_code=404, detail="لم يتم العثور على سيارة إسعاف")
    amb.latitude = payload.latitude
    amb.longitude = payload.longitude
    amb.updated_at = datetime.utcnow()
    db.commit()
    notify_ws("AMBULANCE_LOCATION", {
        "ambulance_id": amb.id,
        "unit_code": amb.unit_code,
        "latitude": amb.latitude,
        "longitude": amb.longitude,
        "assigned_accident_id": amb.assigned_accident_id,
        "status": amb.status,
    })
    return {"status": "updated", "latitude": amb.latitude, "longitude": amb.longitude}


def _extract_blood_type(notes: Optional[str]) -> str:
    if notes and "فصيلة الدم:" in notes:
        try:
            return notes.split("فصيلة الدم:")[1].split("\n")[0].split("،")[0].strip()
        except Exception:
            pass
    return "غير محدد"


def _serialize_accident_for_amb(r: models_db.AccidentRecord, amb_lat: float, amb_lon: float) -> dict:
    dist_scene = _haversine_distance_km(amb_lat, amb_lon, r.latitude or 30.05, r.longitude or 31.24)
    hosp_lat = r.hospital.latitude if r.hospital else None
    hosp_lon = r.hospital.longitude if r.hospital else None
    dist_hosp = _haversine_distance_km(r.latitude or 30.05, r.longitude or 31.24, hosp_lat, hosp_lon) if (hosp_lat and hosp_lon) else None
    return {
        "id": r.id,
        "incident_code": r.incident_code,
        "location_name": r.location_name,
        "city": r.city,
        "latitude": r.latitude,
        "longitude": r.longitude,
        "incident_type": r.incident_type,
        "severity_level": r.severity_level,
        "blood_type": _extract_blood_type(r.investigation_notes),
        "status": r.status,
        "investigation_notes": r.investigation_notes,
        "najda_unit_name": r.najda_unit.unit_name if r.najda_unit else None,
        "hospital_name": r.hospital.hospital_name if r.hospital else None,
        "hospital_latitude": hosp_lat,
        "hospital_longitude": hosp_lon,
        "distance_to_scene_km": round(dist_scene, 2),
        "distance_to_hospital_km": round(dist_hosp, 2) if dist_hosp is not None else None,
        "created_at": _to_utc_iso(r.created_at),
    }


@app.get("/ambulance/missions")
def get_ambulance_missions(
    user: models_db.User = Depends(auth.require_role(["AMBULANCE", "ADMIN"])),
    db: Session = Depends(get_db)
):
    """جلب المهمة الحالية والطلبات المتاحة (غير المحجوزة) وسجل الرحلات المكتملة لسيارة الإسعاف."""
    amb = user.ambulance_unit or db.query(models_db.AmbulanceUnit).first()
    if not amb:
        raise HTTPException(status_code=404, detail="لا توجد سيارة إسعاف مسجلة")

    amb_lat = amb.latitude or 30.05
    amb_lon = amb.longitude or 31.24

    active_mission = None
    if amb.assigned_accident_id:
        acc = db.query(models_db.AccidentRecord).filter(models_db.AccidentRecord.id == amb.assigned_accident_id).first()
        if acc:
            m_row = (
                db.query(models_db.AmbulanceMission)
                .filter(
                    models_db.AmbulanceMission.ambulance_id == amb.id,
                    models_db.AmbulanceMission.accident_id == acc.id,
                    models_db.AmbulanceMission.status == "ACTIVE",
                )
                .order_by(models_db.AmbulanceMission.accepted_at.desc())
                .first()
            )
            active_mission = _serialize_accident_for_amb(acc, amb_lat, amb_lon)
            active_mission["ambulance_status"] = amb.status
            active_mission["accepted_at"] = _to_utc_iso(m_row.accepted_at) if m_row else _to_utc_iso(amb.updated_at)

    # الطلبات المتاحة هي البلاغات النشطة غير المسندة لأي سيارة إسعاف أخرى
    claimed_ids = {
        row[0]
        for row in db.query(models_db.AmbulanceUnit.assigned_accident_id)
        .filter(models_db.AmbulanceUnit.assigned_accident_id.isnot(None))
        .all()
    }
    open_accs = (
        db.query(models_db.AccidentRecord)
        .filter(models_db.AccidentRecord.status.notin_(["Resolved", "Discharged"]))
        .order_by(models_db.AccidentRecord.created_at.desc())
        .limit(25)
        .all()
    )
    available_requests = [
        _serialize_accident_for_amb(r, amb_lat, amb_lon)
        for r in open_accs
        if r.id not in claimed_ids
    ]
    available_requests.sort(key=lambda x: x["distance_to_scene_km"])

    history_rows = (
        db.query(models_db.AmbulanceMission)
        .filter(
            models_db.AmbulanceMission.ambulance_id == amb.id,
            models_db.AmbulanceMission.status == "COMPLETED",
        )
        .order_by(models_db.AmbulanceMission.arrived_at.desc())
        .limit(30)
        .all()
    )
    history = [{
        "id": h.id,
        "accident_id": h.accident_id,
        "incident_code": h.incident_code,
        "location_name": h.location_name,
        "hospital_name": h.hospital_name,
        "blood_type": h.blood_type,
        "accepted_at": _to_utc_iso(h.accepted_at),
        "on_scene_at": _to_utc_iso(h.on_scene_at),
        "transporting_at": _to_utc_iso(h.transporting_at),
        "arrived_at": _to_utc_iso(h.arrived_at),
        "total_duration_seconds": h.total_duration_seconds or 0,
        "distance_to_scene_km": h.distance_to_scene_km or 0.0,
        "distance_to_hospital_km": h.distance_to_hospital_km or 0.0,
    } for h in history_rows]

    return {
        "ambulance": {
            "id": amb.id,
            "unit_code": amb.unit_code,
            "driver_name": amb.driver_name,
            "phone": amb.phone,
            "city": amb.city,
            "latitude": amb.latitude,
            "longitude": amb.longitude,
            "status": amb.status,
            "assigned_accident_id": amb.assigned_accident_id,
        },
        "active_mission": active_mission,
        "available_requests": available_requests,
        "history": history,
    }


@app.post("/accidents/{accident_id}/ambulance-accept")
def accept_ambulance_mission(
    accident_id: int,
    user: models_db.User = Depends(auth.require_role(["AMBULANCE", "ADMIN"])),
    db: Session = Depends(get_db)
):
    """قبول البلاغ حصرياً من سيارة إسعاف واحدة وإغلاقه عن باقي سيارات الإسعاف."""
    amb = user.ambulance_unit or db.query(models_db.AmbulanceUnit).filter(models_db.AmbulanceUnit.status == "AVAILABLE").first()
    if not amb:
        raise HTTPException(status_code=404, detail="لا توجد سيارة إسعاف متاحة")

    if amb.assigned_accident_id and amb.assigned_accident_id != accident_id:
        raise HTTPException(status_code=400, detail="لديك مهمة نشطة حالياً، يجب إنهاؤها أولاً قبل قبول بلاغ جديد")

    other_claimer = db.query(models_db.AmbulanceUnit).filter(
        models_db.AmbulanceUnit.assigned_accident_id == accident_id,
        models_db.AmbulanceUnit.id != amb.id
    ).first()
    if other_claimer:
        raise HTTPException(
            status_code=409,
            detail=f"تم قبول هذا الطلب بالفعل بواسطة وحدة الإسعاف ({other_claimer.unit_code})"
        )

    rec = db.query(models_db.AccidentRecord).filter(models_db.AccidentRecord.id == accident_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="البلاغ غير موجود")
    if rec.status in ("Resolved", "Discharged"):
        raise HTTPException(status_code=400, detail="هذا البلاغ تم إغلاقه بالفعل")

    now_utc = datetime.utcnow()
    dist_scene = _haversine_distance_km(amb.latitude or 30.05, amb.longitude or 31.24, rec.latitude or 30.05, rec.longitude or 31.24)

    amb.assigned_accident_id = accident_id
    amb.status = "EN_ROUTE"
    amb.updated_at = now_utc

    existing_mission = db.query(models_db.AmbulanceMission).filter(
        models_db.AmbulanceMission.ambulance_id == amb.id,
        models_db.AmbulanceMission.accident_id == accident_id,
        models_db.AmbulanceMission.status == "ACTIVE",
    ).first()
    if not existing_mission:
        mission = models_db.AmbulanceMission(
            ambulance_id=amb.id,
            accident_id=rec.id,
            incident_code=rec.incident_code,
            location_name=rec.location_name,
            hospital_name=rec.hospital.hospital_name if rec.hospital else None,
            blood_type=_extract_blood_type(rec.investigation_notes),
            accepted_at=now_utc,
            distance_to_scene_km=round(dist_scene, 2),
            status="ACTIVE",
        )
        db.add(mission)

    now_lbl = datetime.now().strftime("%H:%M")
    rec.investigation_notes = (rec.investigation_notes or "") + f"\n[{now_lbl}] 🚑 تم قبول البلاغ حصرياً والتحرك بواسطة ({amb.unit_code})."
    db.commit()

    notify_ws("ACCIDENT_CLAIMED", {
        "accident_id": rec.id,
        "claimed_by_ambulance_id": amb.id,
        "ambulance_unit": amb.unit_code,
        "ambulance_status": amb.status,
    })
    return {
        "status": "accepted",
        "accident_id": rec.id,
        "ambulance_unit": amb.unit_code,
        "ambulance_status": amb.status,
        "accepted_at": _to_utc_iso(now_utc),
    }


class AmbulanceStatusUpdate(BaseModel):
    status: str  # EN_ROUTE | ON_SCENE | TRANSPORTING | ARRIVED | AVAILABLE
    notes: Optional[str] = None


@app.post("/accidents/{accident_id}/ambulance-status")
def update_ambulance_case_status(
    accident_id: int,
    payload: AmbulanceStatusUpdate,
    user: models_db.User = Depends(auth.require_role(["AMBULANCE", "NAJDA", "ADMIN"])),
    db: Session = Depends(get_db)
):
    amb = user.ambulance_unit or db.query(models_db.AmbulanceUnit).filter(
        models_db.AmbulanceUnit.assigned_accident_id == accident_id
    ).first() or db.query(models_db.AmbulanceUnit).first()
    if not amb:
        raise HTTPException(status_code=404, detail="لا توجد سيارة إسعاف مسجلة")

    other_claimer = db.query(models_db.AmbulanceUnit).filter(
        models_db.AmbulanceUnit.assigned_accident_id == accident_id,
        models_db.AmbulanceUnit.id != amb.id
    ).first()
    if other_claimer:
        raise HTTPException(status_code=409, detail=f"هذا البلاغ محجوز لوحدة أخرى ({other_claimer.unit_code})")

    rec = db.query(models_db.AccidentRecord).filter(models_db.AccidentRecord.id == accident_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="الحادث غير موجود")

    now_utc = datetime.utcnow()
    new_st = payload.status.upper().strip()

    mission = db.query(models_db.AmbulanceMission).filter(
        models_db.AmbulanceMission.ambulance_id == amb.id,
        models_db.AmbulanceMission.accident_id == accident_id,
        models_db.AmbulanceMission.status == "ACTIVE",
    ).order_by(models_db.AmbulanceMission.accepted_at.desc()).first()

    if not mission and new_st != "AVAILABLE":
        mission = models_db.AmbulanceMission(
            ambulance_id=amb.id,
            accident_id=rec.id,
            incident_code=rec.incident_code,
            location_name=rec.location_name,
            hospital_name=rec.hospital.hospital_name if rec.hospital else None,
            blood_type=_extract_blood_type(rec.investigation_notes),
            accepted_at=now_utc,
            status="ACTIVE",
        )
        db.add(mission)

    mission_summary = None
    if mission:
        if new_st == "ON_SCENE" and not mission.on_scene_at:
            mission.on_scene_at = now_utc
        elif new_st == "TRANSPORTING":
            if not mission.on_scene_at:
                mission.on_scene_at = now_utc
            mission.transporting_at = now_utc
            if rec.hospital and rec.hospital.latitude and rec.hospital.longitude:
                mission.distance_to_hospital_km = round(
                    _haversine_distance_km(
                        amb.latitude or rec.latitude or 30.05,
                        amb.longitude or rec.longitude or 31.24,
                        rec.hospital.latitude,
                        rec.hospital.longitude,
                    ),
                    2,
                )
        elif new_st in ("ARRIVED", "AVAILABLE"):
            mission.arrived_at = now_utc
            if not mission.distance_to_hospital_km and rec.hospital and rec.hospital.latitude and rec.hospital.longitude:
                mission.distance_to_hospital_km = round(
                    _haversine_distance_km(
                        rec.latitude or 30.05,
                        rec.longitude or 31.24,
                        rec.hospital.latitude,
                        rec.hospital.longitude,
                    ),
                    2,
                )
            start_ref = mission.accepted_at or now_utc
            mission.total_duration_seconds = max(1, int((now_utc - start_ref).total_seconds()))
            mission.status = "COMPLETED"
            if payload.notes:
                mission.notes = payload.notes.strip()
            mission_summary = {
                "mission_id": mission.id,
                "incident_code": mission.incident_code,
                "hospital_name": mission.hospital_name,
                "total_duration_seconds": mission.total_duration_seconds,
                "accepted_at": _to_utc_iso(mission.accepted_at),
                "arrived_at": _to_utc_iso(mission.arrived_at),
                "distance_to_scene_km": mission.distance_to_scene_km,
                "distance_to_hospital_km": mission.distance_to_hospital_km,
            }

    amb.assigned_accident_id = None if new_st in ("ARRIVED", "AVAILABLE") else accident_id
    amb.status = "AVAILABLE" if new_st in ("ARRIVED", "AVAILABLE") else new_st
    amb.updated_at = now_utc

    now_lbl = datetime.now().strftime("%H:%M")
    status_ar = {
        "EN_ROUTE": "🚑 سيارة الإسعاف في الطريق لموقع الحادث",
        "ON_SCENE": "🩺 المسعفون وصلوا لموقع الحادث",
        "TRANSPORTING": "🏥 تم استلام المصاب وجاري النقل للمستشفى",
        "ARRIVED": "✅ تم تسليم المصاب للمستشفى وإغلاق رحلة الإسعاف",
    }.get(new_st, new_st)
    rec.investigation_notes = (rec.investigation_notes or "") + f"\n[{now_lbl}] {status_ar} ({amb.unit_code})."
    db.commit()

    notify_ws("ACCIDENT_UPDATE", {
        "accident_id": rec.id,
        "ambulance_unit": amb.unit_code,
        "ambulance_status": amb.status,
    })
    return {
        "status": "success",
        "ambulance_status": amb.status,
        "message": status_ar,
        "mission_summary": mission_summary,
    }


# ============================================================
# Phase 5: Real-Time WebSocket Channel
# ============================================================
@app.websocket("/ws/live")
async def websocket_live_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)


# ============================================================
# Secure Server-Side Proxy for TomTom & OpenWeather (.env keys)
# ============================================================
def _get_tomtom_key() -> str:
    return os.getenv("TOMTOM_API_KEY", "").strip()


def _get_weather_key() -> str:
    return os.getenv("OPENWEATHER_API_KEY", "").strip()


def _proxy_fetch(url: str, media_type: str = "application/json") -> Response:
    req = urllib.request.Request(url, headers={"User-Agent": "Egypt-IMERS/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            content = resp.read()
            return Response(content=content, status_code=resp.status, media_type=media_type)
    except urllib.error.HTTPError as e:
        return Response(content=e.read(), status_code=e.code, media_type=media_type)
    except Exception as ex:
        raise HTTPException(status_code=502, detail=f"تعذر الاتصال بالخدمة الخارجية: {ex}")


@app.get("/proxy/weather")
def proxy_openweather(lat: float, lon: float):
    key = _get_weather_key()
    if not key:
        raise HTTPException(status_code=500, detail="OPENWEATHER_API_KEY غير مضبوط في ملف .env")
    url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={key}&units=metric&lang=ar"
    return _proxy_fetch(url)


@app.get("/proxy/tomtom/tile/{z}/{x}/{y}.png")
def proxy_tomtom_tile(z: int, x: int, y: int):
    key = _get_tomtom_key()
    if not key:
        raise HTTPException(status_code=500, detail="TOMTOM_API_KEY غير مضبوط في ملف .env")
    url = f"https://api.tomtom.com/map/1/tile/basic/main/{z}/{x}/{y}.png?key={key}"
    return _proxy_fetch(url, media_type="image/png")


@app.get("/proxy/tomtom/search")
def proxy_tomtom_search(
    q: str,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    limit: int = 6,
    maxFuzzyLevel: int = 4,
    typeahead: Optional[str] = None,
    language: str = "ar",
    countrySet: str = "EG",
):
    key = _get_tomtom_key()
    if not key:
        raise HTTPException(status_code=500, detail="TOMTOM_API_KEY غير مضبوط في ملف .env")
    params = {
        "key": key,
        "language": language,
        "countrySet": countrySet,
        "limit": limit,
        "maxFuzzyLevel": maxFuzzyLevel,
    }
    if typeahead:
        params["typeahead"] = typeahead
    if lat is not None and lon is not None:
        params["lat"] = f"{lat:.6f}"
        params["lon"] = f"{lon:.6f}"
        params["geobias"] = f"point:{lat},{lon}"
    encoded_q = urllib.parse.quote(q)
    url = f"https://api.tomtom.com/search/2/search/{encoded_q}.json?{urllib.parse.urlencode(params)}"
    return _proxy_fetch(url)


@app.get("/proxy/tomtom/nearby")
def proxy_tomtom_nearby(
    lat: float,
    lon: float,
    radius: int = 10000,
    categorySet: str = "7321,8060",
    limit: int = 5,
    language: str = "ar",
):
    key = _get_tomtom_key()
    if not key:
        raise HTTPException(status_code=500, detail="TOMTOM_API_KEY غير مضبوط في ملف .env")
    params = urllib.parse.urlencode({
        "lat": lat,
        "lon": lon,
        "radius": radius,
        "categorySet": categorySet,
        "limit": limit,
        "language": language,
        "key": key,
    })
    url = f"https://api.tomtom.com/search/2/nearbySearch/.json?{params}"
    return _proxy_fetch(url)


@app.get("/proxy/tomtom/route")
def proxy_tomtom_route(origin: str, destination: str, travelMode: str = "car"):
    key = _get_tomtom_key()
    if not key:
        raise HTTPException(status_code=500, detail="TOMTOM_API_KEY غير مضبوط في ملف .env")
    params = urllib.parse.urlencode({
        "key": key,
        "maxAlternatives": 2,
        "alternativeType": "anyRoute",
        "travelMode": travelMode,
        "routeType": "fastest",
        "traffic": "true",
        "sectionType": "traffic",
        "routeRepresentation": "polyline",
    })
    url = f"https://api.tomtom.com/routing/1/calculateRoute/{urllib.parse.quote(origin)}:{urllib.parse.quote(destination)}/json?{params}"
    return _proxy_fetch(url)


@app.get("/proxy/tomtom/incidents")
def proxy_tomtom_incidents(bbox: str, fields: Optional[str] = None, language: str = "ar"):
    key = _get_tomtom_key()
    if not key:
        raise HTTPException(status_code=500, detail="TOMTOM_API_KEY غير مضبوط في ملف .env")
    default_fields = "{incidents{type,geometry{type,coordinates},properties{iconCategory,magnitudeOfDelay,events{description,code,iconCategory},length,delay}}}"
    params = urllib.parse.urlencode({
        "bbox": bbox,
        "fields": fields or default_fields,
        "language": language,
        "timeValidityFilter": "present",
        "key": key,
    })
    url = f"https://api.tomtom.com/traffic/services/5/incidentDetails?{params}"
    return _proxy_fetch(url)


@app.get("/proxy/tomtom/flow")
def proxy_tomtom_flow(lat: float, lon: float):
    key = _get_tomtom_key()
    if not key:
        raise HTTPException(status_code=500, detail="TOMTOM_API_KEY غير مضبوط في ملف .env")
    url = f"https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json?point={lat},{lon}&key={key}"
    return _proxy_fetch(url)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
