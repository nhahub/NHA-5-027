"""Initialize database tables and seed with realistic Egypt mobility and emergency data."""

import datetime
from database import engine, SessionLocal, Base
import models_db
from auth import hash_password


def init_and_seed():
    """Create all tables and seed initial records if they don't already exist."""
    print("⏳ جاري تهيئة جداول قاعدة البيانات...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # 1. Admin Account
        admin_user = db.query(models_db.User).filter(models_db.User.username == "admin").first()
        if not admin_user:
            admin_user = models_db.User(
                username="admin",
                email="admin@egyptmobility.gov.eg",
                phone="01000000000",
                password_hash=hash_password("admin123"),
                role="ADMIN",
                is_active=True,
            )
            db.add(admin_user)
            db.commit()
            print("✅ تم إنشاء حساب الأدمن (admin / admin123)")

        # 2. Driver Account (disabled: drivers register fresh via OTP)
        if False:
            driver_user = models_db.User(
                username="driver_fares",
                email="eng.fares221199@gmail.com",
                phone="01009614120",
                password_hash=hash_password("fares123"),
                role="DRIVER",
                is_active=True,
            )
            db.add(driver_user)
            db.commit()

            driver_profile = models_db.DriverProfile(
                user_id=driver_user.id,
                full_name="فارس علي (سائق معتمد)",
                national_id="30303031805632",
                driver_phone="01009614120",
                emergency_contact_phone="01009614120",
                license_number="EG-2024-9988",
                blood_type="A+",
                chronic_conditions="لا يوجد",
                allergies="بنسلين",
                medical_notes="حساسية شديدة من البنسلين ومشتقاته",
                safety_rating_score=94.5,
                total_trips_count=18,
                total_kilometers_driven=412.5,
            )
            db.add(driver_profile)
            db.commit()

            vehicle = models_db.Vehicle(
                driver_id=driver_profile.id,
                plate_number="ط ر ق 1234",
                make="Toyota",
                model="Corolla",
                model_year=2024,
                color="فضي ميتاليك",
                registration_city="القاهرة",
            )
            db.add(vehicle)
            db.commit()
            print("✅ تم إنشاء حساب وملف السائق التجريبي فارس علي")

        # 3. Najda Units
        najda_user = db.query(models_db.User).filter(models_db.User.username == "najda_cairo").first()
        if not najda_user:
            najda_user = models_db.User(
                username="najda_cairo",
                email="najda.cairo@egyptmobility.gov.eg",
                phone="01150878357",
                password_hash=hash_password("123456"),
                role="NAJDA",
                is_active=True,
            )
            db.add(najda_user)
            db.commit()

        if db.query(models_db.NajdaUnit).count() == 0:
            units = [
                models_db.NajdaUnit(
                    user_id=najda_user.id,
                    unit_name="نجدة القاهرة - قطاع التحرير ووسط البلد",
                    department_type="نجدة",
                    city="القاهرة",
                    district="وسط البلد",
                    latitude=30.0444,
                    longitude=31.2357,
                    coverage_radius_km=15.0,
                    hotline_number="122",
                    direct_phone="01150878357",
                    available_patrols_count=6,
                ),
                models_db.NajdaUnit(
                    unit_name="نجدة الجيزة - قطاع الدائري والمحور",
                    department_type="مرور الطرق السريعة",
                    city="الجيزة",
                    district="الطريق الدائري",
                    latitude=30.0131,
                    longitude=31.2089,
                    coverage_radius_km=25.0,
                    hotline_number="122",
                    direct_phone="01150878357",
                    available_patrols_count=8,
                ),
                models_db.NajdaUnit(
                    unit_name="مرور طريق الإسكندرية الصحراوي",
                    department_type="مرور الطرق السريعة",
                    city="الإسكندرية",
                    district="بوابات الصحراوي",
                    latitude=30.9833,
                    longitude=29.8667,
                    coverage_radius_km=40.0,
                    hotline_number="128",
                    direct_phone="01150878357",
                    available_patrols_count=4,
                ),
            ]
            db.add_all(units)
            db.commit()
            print("✅ تم إضافة نقاط النجدة والمرور")

        # 4. Hospitals
        hosp_user = db.query(models_db.User).filter(models_db.User.username == "hospital_helal").first()
        if not hosp_user:
            hosp_user = models_db.User(
                username="hospital_helal",
                email="helal.hospital@egyptmobility.gov.eg",
                phone="0225750000",
                password_hash=hash_password("123456"),
                role="HOSPITAL",
                is_active=True,
            )
            db.add(hosp_user)
            db.commit()

        if db.query(models_db.Hospital).count() == 0:
            hospitals = [
                models_db.Hospital(
                    user_id=hosp_user.id,
                    hospital_name="مستشفى الهلال للطوارئ والجراحة",
                    city="القاهرة",
                    district="وسط البلد",
                    latitude=30.0560,
                    longitude=31.2420,
                    emergency_phone="0225750000",
                    ambulance_direct_phone="123",
                    trauma_level=1,
                    available_emergency_beds=18,
                    has_blood_bank=True,
                    has_icu=True,
                ),
                models_db.Hospital(
                    hospital_name="مستشفى قصر العيني الفرنساوي للطوارئ",
                    city="القاهرة",
                    district="المنيل",
                    latitude=30.0305,
                    longitude=31.2290,
                    emergency_phone="0223654000",
                    ambulance_direct_phone="123",
                    trauma_level=1,
                    available_emergency_beds=24,
                    has_blood_bank=True,
                    has_icu=True,
                ),
                models_db.Hospital(
                    hospital_name="مجمع معهد ناصر الطبي للطوارئ",
                    city="القاهرة",
                    district="شبرا",
                    latitude=30.0900,
                    longitude=31.2400,
                    emergency_phone="0224320000",
                    ambulance_direct_phone="123",
                    trauma_level=1,
                    available_emergency_beds=30,
                    has_blood_bank=True,
                    has_icu=True,
                ),
            ]
            db.add_all(hospitals)
            db.commit()
            print("✅ تم إضافة المستشفيات ومراكز الطوارئ الكبرى")

        # 5. Accident Records (سجلات الحوادث)
        if db.query(models_db.AccidentRecord).count() == 0:
            hosp_1 = db.query(models_db.Hospital).first()
            najda_1 = db.query(models_db.NajdaUnit).first()

            accidents = [
                models_db.AccidentRecord(
                    incident_code="ACC-2026-0001",
                    location_name="أعلى كوبري 6 أكتوبر - اتجاه الجيزة",
                    road_name="كوبري 6 أكتوبر",
                    city="القاهرة",
                    latitude=30.0520,
                    longitude=31.2380,
                    incident_type="تصادم متتابع (Rear-End)",
                    severity_level="Moderate",
                    risk_score=68.0,
                    casualties_count=3,
                    fatalities_count=0,
                    vehicles_involved_count=2,
                    primary_cause="نعاس مفاجئ وتشتت السائق",
                    adas_driver_status="Drowsy",
                    ear_value=0.14,
                    mar_value=0.45,
                    weather_condition="Foggy",
                    temperature_c=18.5,
                    estimated_speed_at_impact=45,
                    status="Resolved",
                    investigation_notes="تم التدخل السريع بواسطة نجدة وسط البلد وتوجيه المصابين لمستشفى الهلال.",
                    destination_hospital_id=hosp_1.id if hosp_1 else None,
                    assigned_najda_unit_id=najda_1.id if najda_1 else None,
                ),
                models_db.AccidentRecord(
                    incident_code="ACC-2026-0002",
                    location_name="الطريق الدائري - مخرج التجمع الخامس",
                    road_name="الطريق الدائري",
                    city="القاهرة",
                    latitude=30.0050,
                    longitude=31.4250,
                    incident_type="انحراف مفاجئ واصطدام بالحاجز الخرساني",
                    severity_level="Severe",
                    risk_score=88.5,
                    casualties_count=2,
                    fatalities_count=0,
                    vehicles_involved_count=1,
                    primary_cause="استخدام الهاتف والانشغال عن الطريق",
                    adas_driver_status="Distracted",
                    ear_value=0.26,
                    mar_value=0.12,
                    weather_condition="Sunny",
                    temperature_c=29.0,
                    estimated_speed_at_impact=95,
                    status="Under Investigation",
                    investigation_notes="سجل نظام ADAS استخدام هاتف محمول لأكثر من 4 ثوانٍ متصلة قبل الاصطدام.",
                ),
                models_db.AccidentRecord(
                    incident_code="ACC-2026-0003",
                    location_name="طريق الإسكندرية الصحراوي - كم 84",
                    road_name="طريق الإسكندرية الصحراوي",
                    city="الإسكندرية",
                    latitude=30.4500,
                    longitude=30.5000,
                    incident_type="انقلاب مركبة نقل خفيف",
                    severity_level="Minor",
                    risk_score=45.0,
                    casualties_count=1,
                    fatalities_count=0,
                    vehicles_involved_count=1,
                    primary_cause="انفجار إطار مع هبوب رياح",
                    adas_driver_status="Normal",
                    ear_value=0.28,
                    mar_value=0.15,
                    weather_condition="Stormy",
                    temperature_c=22.0,
                    estimated_speed_at_impact=70,
                    status="Resolved",
                    investigation_notes="تم سحب المركبة وإعادة فتح حركة السير بالكامل.",
                ),
            ]
            db.add_all(accidents)
            db.commit()
            print("✅ تم إضافة سجلات الحوادث النموذجية")

    except Exception as e:
        db.rollback()
        print(f"⚠️ خطأ أثناء تهيئة البيانات: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    init_and_seed()
