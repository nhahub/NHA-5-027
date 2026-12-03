"""Pydantic schemas for database requests and responses."""

from datetime import datetime, date, time
from typing import Optional, List
from pydantic import BaseModel, EmailStr


# =========================================================
# Auth & User Schemas
# =========================================================
class SendOtpRequest(BaseModel):
    email: str
    phone: str


class UserRegisterRequest(BaseModel):
    username: str
    phone: str
    email: str
    national_id: str
    password: str
    email_otp: str
    phone_otp: str
    role: Optional[str] = "DRIVER"  # DRIVER, NAJDA, HOSPITAL, ADMIN
    full_name: Optional[str] = "سائق جديد"
    blood_type: Optional[str] = "O+"
    chronic_conditions: Optional[str] = "لا يوجد"
    allergies: Optional[str] = "لا يوجد"
    medical_notes: Optional[str] = ""


class UserLoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    role: str
    full_name: Optional[str] = None


class UserProfileResponse(BaseModel):
    id: int
    username: str
    phone: str
    email: Optional[str]
    role: str
    is_active: bool
    created_at: datetime
    driver_profile: Optional[dict] = None
    najda_unit: Optional[dict] = None
    hospital: Optional[dict] = None


# =========================================================
# Accident Record Schemas
# =========================================================
class AccidentRecordCreate(BaseModel):
    location_name: str
    road_name: Optional[str] = None
    city: str = "القاهرة"
    latitude: float
    longitude: float
    incident_type: str  # تصادم، انقلاب، دهس، حريق
    severity_level: str = "Moderate"  # Minor, Moderate, Severe, Fatal
    risk_score: Optional[float] = 50.0
    casualties_count: int = 0
    fatalities_count: int = 0
    vehicles_involved_count: int = 1
    primary_cause: str
    adas_driver_status: Optional[str] = "Normal"
    ear_value: Optional[float] = None
    mar_value: Optional[float] = None
    weather_condition: Optional[str] = "Sunny"
    temperature_c: Optional[float] = 25.0
    estimated_speed_at_impact: Optional[int] = None
    snapshot_url: Optional[str] = None
    investigation_notes: Optional[str] = None
    driver_id: Optional[int] = None
    assigned_najda_unit_id: Optional[int] = None
    destination_hospital_id: Optional[int] = None


class AccidentRecordResponse(BaseModel):
    id: int
    incident_code: str
    location_name: str
    road_name: Optional[str]
    city: str
    latitude: float
    longitude: float
    incident_type: str
    severity_level: str
    risk_score: float
    casualties_count: int
    fatalities_count: int
    vehicles_involved_count: int
    primary_cause: str
    adas_driver_status: Optional[str]
    weather_condition: Optional[str]
    status: str
    incident_date: Optional[date]
    incident_time: Optional[time]
    snapshot_url: Optional[str]
    driver_name: Optional[str] = None
    hospital_name: Optional[str] = None
    najda_unit_name: Optional[str] = None


# =========================================================
# Najda & Hospital Schemas
# =========================================================
class NajdaUnitResponse(BaseModel):
    id: int
    unit_name: str
    department_type: str
    city: str
    district: str
    latitude: float
    longitude: float
    hotline_number: str
    direct_phone: str
    is_on_duty: bool
    available_patrols_count: int


class HospitalResponse(BaseModel):
    id: int
    hospital_name: str
    city: str
    district: str
    latitude: float
    longitude: float
    emergency_phone: str
    ambulance_direct_phone: str
    trauma_level: int
    available_emergency_beds: int
    has_blood_bank: bool
    has_icu: bool
    is_accepting_emergencies: bool


class AdminCreateAccountRequest(BaseModel):
    role: str  # NAJDA, HOSPITAL, or AMBULANCE
    username: str
    password: str
    phone: str
    email: Optional[str] = None
    entity_name: str
    city: str
    district: Optional[str] = "المركز"
    latitude: float
    longitude: float
    department_type: Optional[str] = "نجدة"
    coverage_radius_km: Optional[float] = 25.0
    available_patrols_count: Optional[int] = 5
    available_emergency_beds: Optional[int] = 15
    trauma_level: Optional[int] = 1
    has_blood_bank: Optional[bool] = True
    has_icu: Optional[bool] = True
    unit_code: Optional[str] = None
    driver_name: Optional[str] = None
