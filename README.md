<div align="center">

<img src="Photo/info.jpeg" width="100%" alt="Egypt IMERS Banner">

# EGYPT IMERS

### Egypt Intelligent Mobility and Emergency Response Platform

**From Reactive to Proactive • Safer Roads, A More Secure Egypt**

<br>

[![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Apache Spark](https://img.shields.io/badge/Apache_Spark-E25A1C?style=for-the-badge&logo=apachespark&logoColor=white)](https://spark.apache.org/)
[![Microsoft Azure](https://img.shields.io/badge/Microsoft_Azure-0078D4?style=for-the-badge&logo=microsoftazure&logoColor=white)](https://azure.microsoft.com/)
[![Databricks](https://img.shields.io/badge/Databricks-FF3621?style=for-the-badge&logo=databricks&logoColor=white)](https://www.databricks.com/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![YOLOv8 / YOLO11](https://img.shields.io/badge/YOLO_Vision-111F68?style=for-the-badge&logo=ultralytics&logoColor=white)](https://ultralytics.com/)
[![Apache Kafka](https://img.shields.io/badge/Apache_Kafka-231F20?style=for-the-badge&logo=apachekafka&logoColor=white)](https://kafka.apache.org/)
[![Leaflet](https://img.shields.io/badge/Leaflet_Maps-199900?style=for-the-badge&logo=leaflet&logoColor=white)](https://leafletjs.com/)

<br>

**3 Data Streams** &nbsp; | &nbsp; **Medallion Architecture** &nbsp; | &nbsp; **3 Predictive ML Models** &nbsp; | &nbsp; **Real-Time ADAS Vision** &nbsp; | &nbsp; **5 Operational Portals** &nbsp; | &nbsp; **[Live Demo](https://smile-registry-genesis-atlas.trycloudflare.com)**

</div>

---

# Table of Contents

1. [Project Overview](#1-project-overview)
2. [Business Problem & Solution](#2-business-problem--solution)
3. [Project Highlights](#3-project-highlights)
4. [Data Sources & Coverage](#4-data-sources--coverage)
5. [System Architecture](#5-system-architecture)
6. [Data Engineering Pipeline](#6-data-engineering-pipeline)
7. [Medallion Architecture (Data Warehouse)](#7-medallion-architecture-data-warehouse)
8. [Artificial Intelligence & Machine Learning Engine](#8-artificial-intelligence--machine-learning-engine)
9. [Real-Time ADAS Computer Vision](#9-real-time-adas-computer-vision)
10. [Operational Database & Cloud Sync](#10-operational-database--cloud-sync)
11. [FastAPI Backend & Serving Layer](#11-fastapi-backend--serving-layer)
12. [Multi-Portal Web Application](#12-multi-portal-web-application)
13. [Safety & Risk Analytics](#13-safety--risk-analytics)
14. [Technology Stack](#14-technology-stack)
15. [Repository Structure](#15-repository-structure)
16. [Installation & Local Setup](#16-installation--local-setup)
17. [Future Roadmap](#17-future-roadmap)
18. [Team](#18-team)

---

# 1. Project Overview

## What is Egypt IMERS?

**Egypt IMERS (Egypt Intelligent Mobility and Emergency Response Platform)** is an end-to-end data engineering, predictive AI, and real-time emergency dispatch platform designed to transform road safety across Egypt from a reactive model into a proactive, data-driven ecosystem.

Instead of treating traffic conditions, weather anomalies, driver behavior, and emergency dispatch as disconnected silos, Egypt IMERS unifies multi-source telemetry, historical incident records, and live computer vision alerts inside a cloud-based **Medallion Architecture** on **Azure Databricks** and **Apache Spark**.

The curated **Gold Layer** and trained ML models support the **FastAPI** serving layer and the real-time event workflow. The platform includes **five web-based operational portals**, supported by a separate in-vehicle ADAS monitoring module:

- **Driver Portal & Smart Live Map** — Real-time 15-minute hazard prediction, safety-first routing, emergency medical IDs, and one-tap SOS triggers.
- **Najda Patrol Radar** — Field police dispatch and live incident geofencing.
- **Ambulance Portal** — Automated ambulance assignment, patient medical card visibility, and fastest-route navigation.
- **Hospital Emergency Portal** — Live ER bed capacity, ICU availability, blood bank status, and incoming trauma alerts.
- **Central Command & Analytics Room** — Nationwide KPIs, driver safety scoring, and predictive risk analytics.

## Solution at a Glance

| Layer | Technologies & Implementation |
|---|---|
| **Data Sources** | TomTom Traffic API, OpenWeatherMap API, Historical Accident Datasets (Egypt & US), Synthetic Telemetry, and Live ADAS Events |
| **Data Ingestion** | Automated API collectors, batch ingestion notebooks, and JSONL real-time event streams |
| **Data Processing** | PySpark, Pandas, SQL, and Azure Databricks Jobs |
| **Data Architecture** | Three-Tier Medallion Architecture (`Bronze` → `Silver` → `Gold`) across 3 data tracks |
| **AI & Computer Vision** | XGBoost, Road Risk & Pure Egypt ML models (Azure ML), plus YOLOv8, YOLOv8-Pose, and YOLO11n |
| **Operational Storage** | Relational SQL Schema (`EgyptTrafficDB`), SQLite local edge cache, and MSSQL cloud synchronization |
| **Serving & Streaming** | FastAPI REST services, JWT authentication, and Apache Kafka real-time event streaming |
| **Application Layer** | 5 Interactive Web Portals built with HTML5, CSS3, JavaScript, and Leaflet Maps |

---

# 2. Business Problem & Solution

Road networks face critical operational bottlenecks that delay life-saving interventions and increase accident severity:

### Reactive Emergency Response
Traditional emergency dispatch relies on manual phone calls after an accident has already occurred, losing critical minutes during the "golden hour" of medical intervention.

### Fragmented Multi-Agency Coordination
Traffic police (Najda), ambulance fleets, and hospital emergency rooms operate on disconnected channels without shared visibility into patient medical profiles (blood type, chronic illnesses, allergies) or live ER bed/ICU capacity.

### Absence of Proactive Hazard Prediction
Drivers lack real-time warnings about high-risk road segments caused by sudden weather shifts, traffic congestion, or historical accident hotspots.

### Unmonitored Driver Fatigue & Distraction
Driver drowsiness, mobile phone usage, and sudden medical emergencies (such as fainting) frequently go undetected until a collision takes place.

## How Egypt IMERS Addresses These Challenges

<div align="center">

| Challenge | Egypt IMERS Solution |
|:---|:---|
| Reactive post-crash reporting | **15-minute predictive hazard scoring** & automated ADAS SOS triggers |
| Disconnected emergency responders | **Unified real-time dispatch pipeline** linking Najda, Ambulance, and Hospitals |
| Blind hospital transfers | **Live ER readiness management** (beds, ICU, blood bank) & instant patient medical cards |
| Unmonitored cabin behavior | **Real-time YOLO computer vision** monitoring driver pose, eyes, and distraction |
| Siloed mobility & weather data | **Cloud Medallion Data Warehouse** unifying batch history and live API telemetry |

</div>

---

# 3. Project Highlights

<div align="center">

| <img src="https://img.shields.io/badge/01-Data%20Engineering-E25A1C?style=flat-square"> | **Multi-Track Medallion Data Warehouse** |
|---|---|
| <img src="https://img.shields.io/badge/02-Predictive%20AI-0078D4?style=flat-square"> | **15-Minute Hazard & Accident Severity Prediction** |
| <img src="https://img.shields.io/badge/03-Computer%20Vision-111F68?style=flat-square"> | **Real-Time YOLOv8 / YOLO11 Driver Monitoring (ADAS)** |
| <img src="https://img.shields.io/badge/04-Real--Time%20Streaming-231F20?style=flat-square"> | **Low-Latency Kafka & FastAPI Dispatch Backbone** |
| <img src="https://img.shields.io/badge/05-Smart%20Geospatial-199900?style=flat-square"> | **Interactive Leaflet Risk Maps & Fastest-Route Navigation** |
| <img src="https://img.shields.io/badge/06-Multi--Portal%20System-16A34A?style=flat-square"> | **5 Operational Web Portals for drivers, responders, hospitals, and command staff** |

</div>

### Key Engineering Capabilities

- **Multi-Source Medallion Pipelines:** Parallel Bronze, Silver, and Gold pipelines handling Egyptian road data (`01_Egypt`), global benchmark accident records (`02_US`), and high-frequency simulation telemetry (`03_Mock`).
- **Dual-Mode Storage & Cloud Sync:** Local SQLite edge persistence synchronized with enterprise Microsoft SQL Server (`sync_sqlite_to_mssql.py`).
- **Automated SOS Escalation:** Seamless bridge from edge ADAS detection (e.g., driver fainting/unconsciousness) directly to Najda patrol units, nearest ambulances, and ready hospitals.
- **Precomputed Safety & Risk Analytics:** Driver behavior classification, risk score progression tracking, and spatial coverage circles across Egyptian governorates.

---

# 4. Data Sources & Coverage

Egypt IMERS integrates real-time external APIs, historical crash datasets, synthetic telemetry, and live cabin vision streams.

<div align="center">

| Source Category | Specific Dataset / API | Role in Platform |
|:---|:---|:---|
| **Real-Time Traffic** | TomTom Traffic API (`DB_tomtom`) | Live road speed, free-flow speed, congestion levels, and incident alerts |
| **Real-Time Weather** | OpenWeatherMap API | Temperature, visibility, precipitation, and adverse weather risk factors |
| **Egypt Road Data** | Egyptian Mobility & Incident Datasets | Localized road segments, governorate hotspots, and regional calibration |
| **Historical Benchmark** | US Accidents Dataset | Large-scale historical feature engineering for accident severity modeling |
| **Synthetic Telemetry** | High-Frequency Simulation (`Mock`) | Stress-testing streaming pipelines, fleet routing, and multi-incident dispatch |
| **Live Vision & Edge** | ADAS Camera & Audio Telemetry | Real-time driver drowsiness, distraction, yawning, and critical SOS events |

</div>

### Dataset Size Summary

| Data Domain | Records | Purpose |
|---|---:|---|
| Egypt Accidents / Road Data | 2,000,000 | Local road-risk and accident analysis |
| US Accidents | 479,951 | Historical accident benchmark and model development |
| Mock Incidents | 10,000 | Simulated incident and telemetry workflow testing |

> Dataset sizes describe the source datasets used in the project. They should not be interpreted as live-event volumes or model-performance results.

---

# 5. System Architecture

## 5.1 End-to-End Data Flow

<div align="center">

<img src="Photo/Flow of Data.gif" width="100%" alt="Egypt IMERS Data Flow Architecture">

**Figure 1 — End-to-End Data Engineering, Azure ML & Real-Time Streaming Workflow**

</div>

## 5.2 Logical System Architecture

```mermaid
flowchart TB

    subgraph SOURCE["01 — DATA SOURCES"]
        TOM["TomTom Traffic API"]
        OWM["OpenWeatherMap API"]
        HIST["Historical Datasets (Egypt & US)"]
        TELEM["Live ADAS Telemetry & Vision"]
    end

    subgraph DW["02 — MEDALLION DATA WAREHOUSE (DATABRICKS & SPARK)"]
        BRONZE[("BRONZE LAYER<br/>Raw Ingestion")]
        SILVER[("SILVER LAYER<br/>Cleaned & Standardized")]
        GOLD[("GOLD LAYER<br/>ml_features, route_risk, safety_analytics")]
        BRONZE --> SILVER --> GOLD
    end

    subgraph ML["03 — AI & PREDICTIVE LAYER (AZURE ML)"]
        XGB["accident_severity_xgboost.pkl"]
        EGY["pure_egypt_model.pkl"]
        RISK["road_risk_model.pkl"]
    end

    subgraph SERVE["04 — SERVING & STREAMING BACKBONE"]
        API["FastAPI Backend (app.py & auth.py)"]
        SQLDB[("Operational DB<br/>SQLite / MSSQL")]
        KAFKA["Apache Kafka<br/>Real-Time Event Broker"]
    end

    subgraph PORTALS["05 — OPERATIONAL WEB PORTALS"]
        P1["Driver Portal & LiveMap"]
        P2["Najda Patrol Radar"]
        P3["Ambulance Portal"]
        P4["Hospital Emergency Portal"]
        P5["Central Command & Analytics"]
    end

    TOM --> BRONZE
    OWM --> BRONZE
    HIST --> BRONZE
    TELEM --> BRONZE

    GOLD --> XGB
    GOLD --> EGY
    GOLD --> RISK

    XGB --> API
    EGY --> API
    RISK --> API
    GOLD --> SQLDB
    SQLDB <--> API
    TELEM --> KAFKA
    API <--> KAFKA

    KAFKA --> P1
    KAFKA --> P2
    KAFKA --> P3
    KAFKA --> P4
    KAFKA --> P5

    classDef source fill:#172554,stroke:#60A5FA,color:#fff
    classDef bronze fill:#78350F,stroke:#F59E0B,color:#fff
    classDef silver fill:#374151,stroke:#CBD5E1,color:#fff
    classDef gold fill:#713F12,stroke:#FDE68A,color:#fff
    classDef ml fill:#312E81,stroke:#818CF8,color:#fff
    classDef serve fill:#164E63,stroke:#22D3EE,color:#fff
    classDef app fill:#14532D,stroke:#4ADE80,color:#fff

    class TOM,OWM,HIST,TELEM source
    class BRONZE bronze
    class SILVER silver
    class GOLD gold
    class XGB,EGY,RISK ml
    class API,SQLDB,KAFKA serve
    class P1,P2,P3,P4,P5 app
```

## 5.3 Component Responsibilities

| Component | Responsibility |
|---|---|
| **Python API & Vision Collectors** | Ingest real-time traffic/weather feeds and capture edge ADAS camera telemetry |
| **Azure Databricks & PySpark** | Distributed ETL processing across Bronze, Silver, and Gold Medallion layers |
| **Azure Machine Learning** | Train and serialize predictive models for road risk and accident severity |
| **Operational SQL Database** | Store transactional state for drivers, medical cards, dispatches, ambulances, and hospitals |
| **FastAPI (`ModelAPI`)** | Expose REST endpoints for ML inference, authentication, dispatch management, and live telemetry |
| **Apache Kafka** | Stream real-time SOS alerts, GPS updates, and hazard notifications across all 5 portals |
| **Leaflet & Web Frontend (`LiveMap`)** | Render interactive geospatial maps, fastest routes, geofenced coverage circles, and dashboards |

---

# 6. Data Engineering Pipeline

The data engineering lifecycle is organized into five automated stages:

1. **Stage 01 — Multi-Source Extraction:** Python ingestion modules fetch live traffic flow segments from TomTom (`DB_tomtom`), current weather metrics from OpenWeatherMap, and real-time driver state events (`adas_events.jsonl`), alongside historical accident datasets.
2. **Stage 02 — Raw Landing (Bronze):** Heterogeneous JSON, CSV, and JSONL payloads are ingested into structured Bronze notebooks (`01_Egypt_Bronze.ipynb`, `02_US_Bronze.ipynb`, `03_Mock_Bronze.ipynb`) preserving source lineage and timestamps.
3. **Stage 03 — Distributed Cleaning & Standardization (Silver):** PySpark transformations handle missing value imputation, geospatial coordinate validation, weather/traffic temporal alignment, and schema harmonization into `silver_road_segments` and `silver_adas_events`.
4. **Stage 04 — Feature Engineering & Aggregation (Gold):** Curated Gold pipelines engineer rolling temporal features, spatial hotspot densities, and driver safety KPIs into `gold.ml_features`, `gold.route_risk`, and `gold.safety_analytics`.
5. **Stage 05 — Model Serving & Operational Sync:** Gold tables feed Azure ML training notebooks (`Model_Training/`) and synchronize operational state with the relational database (`EgyptTrafficDB`) for low-latency FastAPI consumption.

---

# 7. Medallion Architecture (Data Warehouse)

The `data warehouse/` directory organizes three data domains (**Egypt**, **US**, and **Mock**) using the Bronze → Silver → Gold Medallion pattern. The documented source dataset sizes are 2,000,000 Egyptian records, 479,951 US accident records, and 10,000 Mock incident records.

<div align="center">

<img src="https://img.shields.io/badge/BRONZE-Raw%20Ingestion-B45309?style=for-the-badge" alt="Bronze">
<img src="https://img.shields.io/badge/SILVER-Cleaned%20&%20Merged-64748B?style=for-the-badge" alt="Silver">
<img src="https://img.shields.io/badge/GOLD-Curated%20Analytics%20&%20ML-CA8A04?style=for-the-badge" alt="Gold">

</div>

```mermaid
flowchart TD

    subgraph B["BRONZE LAYER (data warehouse/Bronze/)"]
        B1["01_Egypt_Bronze.ipynb"]
        B2["02_US_Bronze.ipynb"]
        B3["03_Mock_Bronze.ipynb"]
    end

    subgraph S["SILVER LAYER (data warehouse/Silver/)"]
        S1["01_Egypt_Silver.ipynb"]
        S2["02_US_Silver.ipynb"]
        S3["03_Mock_Silver.ipynb"]
        ST["silver_road_segments & silver_adas_events"]
        S1 --> ST
        S2 --> ST
        S3 --> ST
    end

    subgraph G["GOLD LAYER (data warehouse/Gold/)"]
        G1["01_Egypt_Gold.ipynb"]
        G2["02_US_Gold.ipynb"]
        G3["03_Mock_Gold.ipynb"]
        GT1["gold.ml_features"]
        GT2["gold.route_risk"]
        GT3["gold.safety_analytics"]
        G1 --> GT1
        G2 --> GT2
        G3 --> GT3
    end

    B1 --> S1
    B2 --> S2
    B3 --> S3
    ST --> G1
    ST --> G2
    ST --> G3

    style B fill:#78350F,stroke:#F59E0B,color:#fff
    style S fill:#374151,stroke:#CBD5E1,color:#fff
    style G fill:#713F12,stroke:#FDE68A,color:#fff
```

## Layer Breakdown

| Medallion Layer | Notebooks | Core Tables & Responsibilities |
|---|---|---|
| **Bronze** | `01_Egypt_Bronze.ipynb`<br>`02_US_Bronze.ipynb`<br>`03_Mock_Bronze.ipynb` | Raw ingestion of TomTom snapshots, weather observations, historical crash logs, and raw ADAS JSONL telemetry |
| **Silver** | `01_Egypt_Silver.ipynb`<br>`02_US_Silver.ipynb`<br>`03_Mock_Silver.ipynb` | Deduplication, unit normalization, spatial-temporal joins, and standardized `silver_road_segments` & `silver_adas_events` tables |
| **Gold** | `01_Egypt_Gold.ipynb`<br>`02_US_Gold.ipynb`<br>`03_Mock_Gold.ipynb` | Business-ready analytical tables (`gold.ml_features`, `gold.route_risk`, `gold.safety_analytics`) powering ML models and dashboards |

---

# 8. Artificial Intelligence & Machine Learning Engine

The `Model_Training/` notebooks are used to train three specialized models stored in `ModelAPI/models/`. The dataset-to-model mapping below reflects the project artifacts and training notebooks:

| Model Artifact | Training Notebook | Core Objective |
|---|---|---|
| `accident_severity_xgboost.pkl` | `01_Egypt_Model_Data.ipynb` | XGBoost model trained using the Egyptian accident dataset (2 million records) |
| `pure_egypt_model.pkl` | `02_Mock_Model_Data.ipynb` | Model trained using the Mock Incidents dataset (10,000 records) |
| `road_risk_model.pkl` | `03_US_Model_Data.ipynb` | Road-risk model trained using the US Accidents dataset (479,951 records) |

### Predictive Capabilities
The README describes the intended prediction workflow. Add measured Accuracy, Precision, Recall, F1-score, and ROC-AUC values only after verifying them against the final evaluation outputs for each model; no unverified performance figures are stated here.

- **15-Minute Proactive Hazard Prediction:** Evaluates upcoming road segments along a driver's route and classifies risk levels (`Safe`, `Moderate`, `High Risk`, `Critical`).
- **Safety-First Routing:** Integrates predicted segment risk scores with live TomTom traffic speeds to recommend safer alternative routes rather than relying solely on shortest distance.

---

# 9. Real-Time ADAS Computer Vision

The `ADAS/` module acts as an intelligent in-cabin co-pilot running real-time computer vision and audio alerts (`ADAS/audio/`).

## Vision Models & Pipeline

| File / Model | Role |
|---|---|
| `yolov8n.pt` & `yolo11n.pt` | Lightweight object detection models identifying mobile phone distraction and cabin hazards at high FPS |
| `yolov8n-pose.pt` | Human keypoint and head-pose estimation model detecting driver fatigue, head nodding, and sudden fainting/unconsciousness |
| `live_driver_monitor.py` | Real-time webcam/camera inference loop calculating eye/head state metrics and issuing immediate voice warnings |
| `adas_full.py` & `ADAS.ipynb` | Complete ADAS evaluation pipeline and experimental calibration notebook |
| `adas_streaming.py` | Streams structured JSONL telemetry (`adas_events.jsonl`) to the backend API and Kafka broker |

### Automated SOS Escalation Workflow
When the ADAS module detects a **Critical Event** (such as prolonged eye closure, severe drowsiness, or driver fainting/unconsciousness):
1. An immediate voice alert is triggered inside the vehicle (`ADAS/audio/`).
2. If unacknowledged, `adas_streaming.py` dispatches an automated **Critical SOS payload** containing GPS coordinates, event classification, and driver ID.
3. The platform automatically attaches the driver's **Emergency Medical Card** (blood type, chronic conditions, allergies) and alerts the nearest **Najda unit**, **Ambulance**, and **Hospital**.

---

# 10. Operational Database & Cloud Sync

The `DB/` module provides a hybrid relational database architecture designed for both local edge resilience and centralized cloud persistence.

| Component | Description |
|---|---|
| `EgyptTrafficDB_Complete_Schema.sql` | Full relational DDL schema defining tables for Drivers, Medical Profiles, Vehicles, Incidents, Najda Units, Ambulances, Hospitals, and ADAS Logs |
| `EgyptTrafficDB_local.sqlite` | Lightweight local SQLite database enabling instant read/write operations during local execution and offline edge testing |
| `sync_sqlite_to_mssql.py` | Automated ETL synchronization script replicating local SQLite transactions and snapshots (`DB/snapshots/`) to cloud **Microsoft SQL Server (MSSQL)** |
| `driver_profile.json` & `driver_profiles_extra.json` | Structured driver identity and emergency medical records |
| `emergency_dispatches.jsonl` | Append-only audit log of all emergency SOS triggers, ambulance assignments, and hospital handoffs |

---

# 11. FastAPI Backend & Serving Layer

The `ModelAPI/` directory implements a modular **FastAPI** backend serving ML predictions, authentication, and real-time operational endpoints:

| Module | Responsibility |
|---|---|
| `app.py` | Core FastAPI application exposing REST endpoints for road risk inference, SOS dispatch lifecycle, fleet telemetry, and dashboard aggregations |
| `auth.py` | Role-based authentication and session security across Driver, Najda, Ambulance, Hospital, and Admin accounts |
| `models_db.py` | SQLAlchemy ORM models mapping application entities to the relational database |
| `schemas_db.py` | Pydantic request/response validation schemas ensuring strict data contracts |
| `seed_db.py` | Database initialization script populating realistic Egyptian governorate hospitals, ambulance units, Najda patrols, and driver profiles |

---

# 12. Multi-Portal Web Application

The `LiveMap/` module provides a complete suite of interactive Arabic/English operational portals powered by **Leaflet Maps** and real-time data feeds.

## 12.1 Unified Login & Home Portal (`index.html`)

<div align="center">
<img src="Photo/Home.png" width="100%" alt="Egypt IMERS Home & Login Portal">
</div>

- Role-based authentication gateway with National ID verification, emergency medical card registration, and instant overview of platform capabilities.

## 12.2 Driver Portal & Live Smart Risk Map (`DriverPortal.html` & `LiveMap.html`)

<div align="center">
<img src="Photo/Driver.png" width="100%" alt="Driver Portal">
</div>

<br>

<div align="center">
<img src="Photo/Map.png" width="100%" alt="Smart Live Risk Map">
</div>

- **Driver Profile & Medical ID:** Stores blood type (e.g., `O+`), chronic conditions, drug allergies (e.g., Penicillin), and emergency family contacts.
- **Interactive Hazard Map:** Displays real-time road status, congestion speed vs. free-flow speed, weather temperature/visibility, nearby hospitals, pharmacies, fuel stations, and active hazard markers.
- **One-Tap SOS & Eyewitness Reporting:** Allows drivers to broadcast personal emergencies or report witnessed road accidents with a single click.

## 12.3 Najda Patrol Radar (`NajdaRadar.html`)

<div align="center">
<img src="Photo/Rescue.png" width="100%" alt="Najda Patrol Radar">
</div>

- Sector-based live radar (e.g., Alexandria Desert Road Traffic Sector) displaying incoming critical ADAS/SOS alerts, vehicle plate numbers, severity levels, and one-click patrol dispatch.

## 12.4 Ambulance Field Portal (`AmbulancePortal.html`)

<div align="center">
<img src="Photo/Ambulance.png" width="100%" alt="Ambulance Portal">
</div>

- Exclusive incident reservation, real-time GPS tracking, patient medical card preview en route, and automated fastest-path routing to the receiving hospital.

## 12.5 Hospital Emergency Reception (`HospitalPortal.html`)

<div align="center">
<img src="Photo/Hospital.png" width="100%" alt="Hospital Portal">
</div>

- Real-time ER readiness management (available emergency beds, ICU status, blood bank stock), incoming ambulance ETA tracking, and pre-arrival patient medical cards.

## 12.6 Central Command & Safety Analytics (`AdminDashboard.html` & `Dashboard.html`)

<div align="center">
<img src="Photo/Admin.png" width="100%" alt="Central Command Admin Room">
</div>

<br>

<div align="center">
<img src="Photo/Dashboard.png" width="100%" alt="Advanced Safety Analytics Dashboard">
</div>

- Nationwide operational command center tracking total accidents, active incidents, connected hospitals, ambulance/Najda coverage circles, and driver behavior analytics.

---

# 13. Safety & Risk Analytics

The Gold analytical layer is intended to provide curated safety metrics for the Central Analytics Room. The metrics displayed by the application should be interpreted according to the underlying dataset and the latest pipeline refresh:

### Driver Safety Score & Risk Index
- **Nationwide Safety Score:** Aggregates normal attention intervals against warning and critical ADAS events (e.g., `80.2%` fleet safety score across monitored trips).
- **Dynamic Risk Score Progression:** Tracks minute-by-minute average and peak risk scores (`0–100` scale) throughout active trips.
- **ADAS Event Classification:** Breaks down driver behavior into distinct categories:
  - Normal Attention Intervals
  - Distraction & Mobile Phone Usage
  - Repeated Yawning & Fatigue
  - Drowsiness & Critical Unconsciousness (`SOS`)

---

# 14. Technology Stack

<div align="center">

### Languages & Core Frameworks
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-4479A1?style=for-the-badge&logo=databricks&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)
![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=for-the-badge&logo=css3&logoColor=white)

### Big Data & Cloud Engineering
![Apache Spark](https://img.shields.io/badge/Apache_Spark-E25A1C?style=flat-square&logo=apachespark&logoColor=white)
![PySpark](https://img.shields.io/badge/PySpark-E25A1C?style=flat-square&logo=apachespark&logoColor=white)
![Databricks](https://img.shields.io/badge/Databricks-FF3621?style=flat-square&logo=databricks&logoColor=white)
![Microsoft Azure](https://img.shields.io/badge/Microsoft_Azure-0078D4?style=flat-square&logo=microsoftazure&logoColor=white)
![Azure ML](https://img.shields.io/badge/Azure_ML-0078D4?style=flat-square&logo=microsoftazure&logoColor=white)
![Apache Kafka](https://img.shields.io/badge/Apache_Kafka-231F20?style=flat-square&logo=apachekafka&logoColor=white)

### AI, Machine Learning & Computer Vision
![XGBoost](https://img.shields.io/badge/XGBoost-EB4223?style=flat-square)
![Scikit-Learn](https://img.shields.io/badge/Scikit--Learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)
![YOLOv8 / YOLO11](https://img.shields.io/badge/Ultralytics_YOLO-111F68?style=flat-square)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=flat-square&logo=opencv&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=flat-square&logo=pandas&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=flat-square&logo=numpy&logoColor=white)

### Backend, Databases & Geospatial Frontend
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)
![Microsoft SQL Server](https://img.shields.io/badge/MSSQL-CC2927?style=flat-square&logo=microsoftsqlserver&logoColor=white)
![Leaflet](https://img.shields.io/badge/Leaflet-199900?style=flat-square&logo=leaflet&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)

</div>

---

# 15. Repository Structure

```text
NHA-5-027/
│
├── ADAS/                                  # Real-Time Driver Monitoring & Computer Vision
│   ├── audio/                             # Voice warning & SOS alert audio files
│   ├── models/                            # Additional ADAS model weights
│   ├── ADAS.ipynb                         # ADAS calibration & experimentation notebook
│   ├── adas_events.jsonl                  # Real-time ADAS event stream log
│   ├── adas_full.py                       # Full ADAS inference & alert pipeline
│   ├── adas_streaming.py                  # Live telemetry & SOS event streamer
│   ├── live_driver_monitor.py             # Real-time webcam driver fatigue/pose monitor
│   ├── yolo11n.pt                         # YOLO11 Nano object detection weights
│   ├── yolov8n-pose.pt                    # YOLOv8 Pose estimation weights
│   └── yolov8n.pt                         # YOLOv8 Nano detection weights
│
├── DB/                                    # Operational Databases & Cloud Sync
│   ├── DB_tomtom/                         # TomTom live traffic data snapshots
│   ├── snapshots/                         # Historical database state backups
│   ├── EgyptTrafficDB_Complete_Schema.sql # Relational database DDL schema
│   ├── EgyptTrafficDB_local.sqlite        # Local SQLite operational database
│   ├── driver_profile.json                # Core driver & medical card records
│   ├── driver_profiles_extra.json         # Extended fleet driver profiles
│   ├── emergency_dispatches.jsonl         # Emergency SOS & dispatch audit log
│   └── sync_sqlite_to_mssql.py            # SQLite-to-MSSQL cloud synchronization script
│
├── LiveMap/                               # 5 Operational Web Portals & Geospatial UI
│   ├── AdminDashboard.html                # Central Command & Operations Room
│   ├── AmbulancePortal.html               # Field Ambulance Dispatch & Routing Portal
│   ├── Dashboard.html                     # Advanced Safety & Risk Analytics Dashboard
│   ├── DriverPortal.html                  # Driver Profile, Medical ID & SOS Portal
│   ├── HospitalPortal.html                # Hospital ER Readiness & Trauma Reception
│   ├── LiveMap.html                       # Interactive Real-Time Hazard & Route Map
│   ├── NajdaRadar.html                    # Traffic Police (Najda) Field Radar
│   ├── design.css                         # Unified RTL/LTR styling system
│   └── index.html                         # Main landing & role-based login gateway
│
├── ModelAPI/                              # FastAPI Backend & ML Model Serving
│   ├── models/                            # Serialized ML models
│   │   ├── accident_severity_xgboost.pkl  # Accident severity classifier
│   │   ├── pure_egypt_model.pkl           # Egypt-calibrated risk model
│   │   └── road_risk_model.pkl            # 15-minute road hazard prediction model
│   ├── app.py                             # FastAPI server & REST endpoints
│   ├── auth.py                            # Authentication & role authorization
│   ├── models_db.py                       # SQLAlchemy ORM models
│   ├── schemas_db.py                      # Pydantic validation schemas
│   └── seed_db.py                         # Database seeding utility
│
├── Model_Training/                        # Azure ML Training Pipelines
│   ├── 01_Egypt_Model_Data.ipynb          # Egypt road risk model training
│   ├── 02_Mock_Model_Data.ipynb           # Telemetry hazard model training
│   └── 03_US_Model_Data.ipynb             # Accident severity XGBoost training
│
├── Photo/                                 # Documentation Assets & Portal Screenshots
│   ├── Admin.png
│   ├── Ambulance.png
│   ├── Dashboard.png
│   ├── Driver.png
│   ├── Flow of Data.gif
│   ├── Home.png
│   ├── Hospital.png
│   ├── Map.png
│   ├── Rescue.png
│   └── info.jpeg
│
├── data warehouse/                        # Medallion Architecture Notebooks
│   ├── Bronze/
│   │   ├── 01_Egypt_Bronze.ipynb
│   │   ├── 02_US_Bronze.ipynb
│   │   └── 03_Mock_Bronze.ipynb
│   ├── Silver/
│   │   ├── 01_Egypt_Silver.ipynb
│   │   ├── 02_US_Silver.ipynb
│   │   └── 03_Mock_Silver.ipynb
│   └── Gold/
│       ├── 01_Egypt_Gold.ipynb
│       ├── 02_US_Gold.ipynb
│       └── 03_Mock_Gold.ipynb
│
└── README.md
```

---

# 16. Installation & Local Setup

Follow these steps to run **Egypt IMERS** locally:

### 1. Clone the Repository
```bash
git clone https://github.com/nhahub/NHA-5-027.git
cd NHA-5-027
```

### 2. Create a Virtual Environment & Install Dependencies
```bash
python -m venv venv
source venv/bin/activate        # On Linux/macOS
# venv\\Scripts\\activate         # On Windows

pip install fastapi uvicorn sqlalchemy pydantic xgboost scikit-learn pandas numpy ultralytics opencv-python pyodbc requests
```

> Install any additional dependencies required by the specific component you plan to run. Databricks notebooks, Kafka services, Azure resources, and external APIs may require separate configuration and are not started by the local commands below.

### 3. Initialize & Seed the Operational Database
```bash
cd ModelAPI
python seed_db.py
```
*(Optional)* Synchronize local SQLite records to cloud MSSQL:
```bash
python ../DB/sync_sqlite_to_mssql.py
```

### 4. Start the FastAPI Backend Server
```bash
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

### 5. Launch the ADAS Driver Monitoring System
In a separate terminal window:
```bash
cd ADAS
python live_driver_monitor.py
```

### 6. Open the Operational Web Portals
Open `LiveMap/index.html` in your browser (or serve via Live Server / Python HTTP server):
```bash
cd LiveMap
python -m http.server 5500
```
Navigate to `http://localhost:5500` to access the **Driver**, **Najda**, **Ambulance**, **Hospital**, and **Admin** portals.

## Configuration, Secrets & Data Safety

Before running the project, configure the required service credentials and connection settings for the modules you intend to use (for example, traffic/weather API credentials, database connections, and any Kafka broker settings).

- Keep API keys, database passwords, JWT secrets, and cloud credentials outside source code.
- Use a local environment file for development and provide a sanitized `.env.example` containing variable names only.
- Do not commit real driver profiles, national IDs, medical records, dispatch logs, local database files, or database snapshots.
- Use synthetic or anonymized records in public demonstrations.
- Review the repository's `.gitignore` before pushing changes to GitHub.

The exact environment variable names and service endpoints should be taken from the project's configuration files; they are intentionally not guessed in this README.

---

# 17. Future Roadmap

```mermaid
flowchart LR

    A["Current Platform<br/>(Egypt IMERS v1.0)"]
    B["Expanded Governorate<br/>Coverage"]
    C["IoT Vehicle OBD-II<br/>Telemetry Integration"]
    D["Deep Reinforcement<br/>Dynamic Fleet Routing"]
    E["Multi-Camera Edge<br/>ADAS Hardware"]
    F["National Emergency<br/>122 / 123 API Bridge"]

    A --> B --> C --> D --> E --> F

    style A fill:#14532D,stroke:#4ADE80,color:#fff
    style B fill:#1D4ED8,stroke:#93C5FD,color:#fff
    style C fill:#1D4ED8,stroke:#93C5FD,color:#fff
    style D fill:#713F12,stroke:#FDE68A,color:#fff
    style E fill:#374151,stroke:#CBD5E1,color:#fff
    style F fill:#374151,stroke:#CBD5E1,color:#fff
```

| Planned Enhancement | Objective |
|---|---|
| **Expanded Governorate Coverage** | Scale road segment risk modeling and hospital/ambulance networks across all 27 Egyptian governorates |
| **IoT & OBD-II Vehicle Telemetry** | Ingest live vehicle CAN-bus metrics (braking force, RPM, airbag triggers) alongside camera vision |
| **Advanced Deep Learning Models** | Incorporate spatiotemporal Graph Neural Networks (GNNs) for city-wide traffic congestion propagation |
| **Dedicated Mobile Apps** | Native iOS/Android apps for drivers and paramedics with offline map caching |

---

# 18. Team

<div align="center">

## Digital Egypt Pioneers Initiative (DEPI) — Skills Dynamix

**Track: Microsoft Data Engineer**

**Project No. 27 — Group `ALX5_AIS5_S2` — Team: Risk Rangers**

**Supervisor: Eng. Mohamed Hamed**

</div>

| Team Member | Role |
|---|---|
| **Faris Ali** | Team Lead |
| **Mohamed Saad** | Team member |
| **Mohamed Marouf** | Team member |
| **Aser Mohamed** | Team member |

---

<div align="center">

# EGYPT IMERS

### From Reactive to Proactive • Safer Roads, A More Secure Egypt.

**Built as part of the Digital Egypt Pioneers Initiative (DEPI).**

</div>
