"""SQLAlchemy ORM models matching EgyptTrafficDB Schema."""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Date, Time, Text, ForeignKey
)
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(150), unique=True, nullable=True, index=True)
    phone = Column(String(20), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="DRIVER")  # ADMIN, DRIVER, NAJDA, HOSPITAL, AMBULANCE
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)

    # Relationships
    driver_profile = relationship("DriverProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    najda_unit = relationship("NajdaUnit", back_populates="user", uselist=False)
    hospital = relationship("Hospital", back_populates="user", uselist=False)
    ambulance_unit = relationship("AmbulanceUnit", back_populates="user", uselist=False)


class DriverProfile(Base):
    __tablename__ = "driver_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    national_id = Column(String(20), unique=True, nullable=False, index=True)
    driver_phone = Column(String(20), nullable=False)
    emergency_contact_phone = Column(String(20), nullable=False)
    license_number = Column(String(50), nullable=True)

    # Medical ID
    blood_type = Column(String(10), default="O+")
    chronic_conditions = Column(String(255), default="لا يوجد")
    allergies = Column(String(255), default="لا يوجد")
    medical_notes = Column(String(500), default="لا توجد موانع طبية")

    photo_url = Column(String(500), nullable=True)
    id_card_photo_url = Column(String(500), nullable=True)
    safety_rating_score = Column(Float, default=100.0)
    total_trips_count = Column(Integer, default=0)
    total_kilometers_driven = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="driver_profile")
    vehicles = relationship("Vehicle", back_populates="driver", cascade="all, delete-orphan")
    accidents = relationship("AccidentRecord", back_populates="driver")
    emergency_dispatches = relationship("EmergencyDispatch", back_populates="driver")
    trips = relationship("Trip", back_populates="driver")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True)
    driver_id = Column(Integer, ForeignKey("driver_profiles.id", ondelete="CASCADE"), nullable=False)
    plate_number = Column(String(50), unique=True, nullable=False)
    make = Column(String(50), nullable=False)
    model = Column(String(50), nullable=False)
    model_year = Column(Integer, nullable=False)
    color = Column(String(30), nullable=False)
    registration_city = Column(String(50), default="القاهرة")
    created_at = Column(DateTime, default=datetime.utcnow)

    driver = relationship("DriverProfile", back_populates="vehicles")


class NajdaUnit(Base):
    __tablename__ = "najda_units"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=True)
    unit_name = Column(String(150), nullable=False)
    department_type = Column(String(50), default="نجدة")
    city = Column(String(50), nullable=False, index=True)
    district = Column(String(100), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    coverage_radius_km = Column(Float, default=25.0)
    hotline_number = Column(String(20), default="122")
    direct_phone = Column(String(20), nullable=False)
    is_on_duty = Column(Boolean, default=True)
    available_patrols_count = Column(Integer, default=5)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="najda_unit")
    accidents = relationship("AccidentRecord", back_populates="najda_unit")
    dispatches = relationship("EmergencyDispatch", back_populates="najda_unit")


class Hospital(Base):
    __tablename__ = "hospitals"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=True)
    hospital_name = Column(String(150), nullable=False)
    city = Column(String(50), nullable=False, index=True)
    district = Column(String(100), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    emergency_phone = Column(String(20), nullable=False)
    ambulance_direct_phone = Column(String(20), default="123")
    trauma_level = Column(Integer, default=1)
    available_emergency_beds = Column(Integer, default=15)
    has_blood_bank = Column(Boolean, default=True)
    has_icu = Column(Boolean, default=True)
    is_accepting_emergencies = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="hospital")
    accidents = relationship("AccidentRecord", back_populates="hospital")
    dispatches = relationship("EmergencyDispatch", back_populates="hospital")


class AccidentRecord(Base):
    __tablename__ = "accident_records"

    id = Column(Integer, primary_key=True, index=True)
    incident_code = Column(String(50), unique=True, nullable=False, index=True)
    driver_id = Column(Integer, ForeignKey("driver_profiles.id"), nullable=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True)
    assigned_najda_unit_id = Column(Integer, ForeignKey("najda_units.id"), nullable=True)
    destination_hospital_id = Column(Integer, ForeignKey("hospitals.id"), nullable=True)

    incident_date = Column(Date, default=lambda: datetime.now().date())
    incident_time = Column(Time, default=lambda: datetime.now().time())
    location_name = Column(String(255), nullable=False)
    road_name = Column(String(150), nullable=True)
    city = Column(String(50), nullable=False, default="القاهرة", index=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)

    incident_type = Column(String(100), nullable=False)
    severity_level = Column(String(50), nullable=False, default="Moderate", index=True)  # Minor, Moderate, Severe, Fatal
    risk_score = Column(Float, default=50.0)

    casualties_count = Column(Integer, default=0)
    fatalities_count = Column(Integer, default=0)
    vehicles_involved_count = Column(Integer, default=1)

    primary_cause = Column(String(150), nullable=False)
    adas_driver_status = Column(String(100), nullable=True)  # Normal, Drowsy, Distracted, Fainting
    ear_value = Column(Float, nullable=True)
    mar_value = Column(Float, nullable=True)

    weather_condition = Column(String(50), default="Sunny")
    temperature_c = Column(Float, nullable=True)
    estimated_speed_at_impact = Column(Integer, nullable=True)

    snapshot_url = Column(String(500), nullable=True)
    investigation_notes = Column(Text, nullable=True)
    status = Column(String(50), default="Open", index=True)  # Open, Under Investigation, Resolved, Archived
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    driver = relationship("DriverProfile", back_populates="accidents")
    najda_unit = relationship("NajdaUnit", back_populates="accidents")
    hospital = relationship("Hospital", back_populates="accidents")


class EmergencyDispatch(Base):
    __tablename__ = "emergency_dispatches"

    id = Column(Integer, primary_key=True, index=True)
    dispatch_code = Column(String(50), unique=True, nullable=False, index=True)
    driver_id = Column(Integer, ForeignKey("driver_profiles.id"), nullable=True)
    assigned_najda_unit_id = Column(Integer, ForeignKey("najda_units.id"), nullable=True)
    destination_hospital_id = Column(Integer, ForeignKey("hospitals.id"), nullable=True)

    trigger_type = Column(String(30), nullable=False)  # FAINTING, MANUAL_SOS, COLLISION_DETECTED
    driver_state = Column(String(50), default="Drowsy")
    ear_reading = Column(Float, nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    google_maps_link = Column(String(500), nullable=False)

    snapshot_url = Column(String(500), nullable=True)
    report_text = Column(Text, nullable=False)
    is_test_mode = Column(Boolean, default=True)
    status = Column(String(50), default="PENDING", index=True)

    triggered_at = Column(DateTime, default=datetime.utcnow)
    acknowledged_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    driver = relationship("DriverProfile", back_populates="emergency_dispatches")
    najda_unit = relationship("NajdaUnit", back_populates="dispatches")
    hospital = relationship("Hospital", back_populates="dispatches")


class Trip(Base):
    __tablename__ = "trips"

    id = Column(Integer, primary_key=True, index=True)
    driver_id = Column(Integer, ForeignKey("driver_profiles.id"), nullable=False)
    start_location = Column(String(200), nullable=False)
    end_location = Column(String(200), nullable=False)
    start_lat = Column(Float, nullable=False)
    start_lon = Column(Float, nullable=False)
    end_lat = Column(Float, nullable=False)
    end_lon = Column(Float, nullable=False)
    distance_km = Column(Float, default=0.0)
    duration_minutes = Column(Integer, default=0)
    trip_safety_score = Column(Integer, default=100)
    drowsy_alerts_count = Column(Integer, default=0)
    distraction_alerts_count = Column(Integer, default=0)
    phone_usage_alerts_count = Column(Integer, default=0)
    started_at = Column(DateTime, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)

    driver = relationship("DriverProfile", back_populates="trips")


class AmbulanceUnit(Base):
    __tablename__ = "ambulance_units"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=True)
    unit_code = Column(String(50), unique=True, nullable=False)
    driver_name = Column(String(100), nullable=False)
    phone = Column(String(20), nullable=False)
    city = Column(String(50), default="القاهرة")
    latitude = Column(Float, default=30.05)
    longitude = Column(Float, default=31.24)
    status = Column(String(30), default="AVAILABLE")  # AVAILABLE, EN_ROUTE, ON_SCENE, TRANSPORTING
    assigned_accident_id = Column(Integer, ForeignKey("accident_records.id"), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="ambulance_unit")


class AmbulanceMission(Base):
    __tablename__ = "ambulance_missions"

    id = Column(Integer, primary_key=True, index=True)
    ambulance_id = Column(Integer, ForeignKey("ambulance_units.id"), nullable=False, index=True)
    accident_id = Column(Integer, ForeignKey("accident_records.id"), nullable=False, index=True)
    incident_code = Column(String(50), nullable=False)
    location_name = Column(String(255), nullable=True)
    hospital_name = Column(String(200), nullable=True)
    blood_type = Column(String(20), nullable=True)
    accepted_at = Column(DateTime, default=datetime.utcnow)
    on_scene_at = Column(DateTime, nullable=True)
    transporting_at = Column(DateTime, nullable=True)
    arrived_at = Column(DateTime, nullable=True)
    total_duration_seconds = Column(Integer, default=0)
    distance_to_scene_km = Column(Float, default=0.0)
    distance_to_hospital_km = Column(Float, default=0.0)
    status = Column(String(30), default="ACTIVE")  # ACTIVE | COMPLETED
    notes = Column(Text, nullable=True)
