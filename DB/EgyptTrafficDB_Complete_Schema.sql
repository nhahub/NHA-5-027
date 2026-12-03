-- ============================================================================
-- منظومة التنقل الذكي والاستجابة للطوارئ - جمهورية مصر العربية
-- Egypt Intelligent Mobility & Emergency Response Platform
-- قاعدة البيانات الشاملة: Microsoft SQL Server (T-SQL)
-- ============================================================================

-- 1. إنشاء قاعدة البيانات
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = N'EgyptTrafficDB')
BEGIN
    CREATE DATABASE EgyptTrafficDB;
    PRINT '✅ Database EgyptTrafficDB created successfully.';
END
GO

USE EgyptTrafficDB;
GO

-- ============================================================================
-- 2. جدول المستخدمين والأدوار (Users & Roles)
-- ============================================================================
IF OBJECT_ID('dbo.Users', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.Users (
        UserID INT IDENTITY(1,1) PRIMARY KEY,
        Username NVARCHAR(100) NOT NULL UNIQUE,
        Email NVARCHAR(150) NULL UNIQUE,
        Phone NVARCHAR(20) NOT NULL UNIQUE,
        PasswordHash NVARCHAR(255) NOT NULL,
        Role NVARCHAR(30) NOT NULL CHECK (Role IN ('ADMIN', 'DRIVER', 'NAJDA', 'HOSPITAL')),
        IsActive BIT DEFAULT 1,
        CreatedAt DATETIME2 DEFAULT SYSDATETIME(),
        LastLogin DATETIME2 NULL
    );
    PRINT '✅ Table Users created.';
END
GO

-- ============================================================================
-- 3. جدول ملفات السائقين والهوية الطبية (Driver Profiles & Medical ID)
-- ============================================================================
IF OBJECT_ID('dbo.DriverProfiles', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.DriverProfiles (
        DriverID INT IDENTITY(1,1) PRIMARY KEY,
        UserID INT NOT NULL UNIQUE FOREIGN KEY REFERENCES dbo.Users(UserID) ON DELETE CASCADE,
        FullName NVARCHAR(150) NOT NULL,
        NationalID VARCHAR(20) NOT NULL UNIQUE,
        DriverPhone VARCHAR(20) NOT NULL,
        EmergencyContactPhone VARCHAR(20) NOT NULL,
        LicenseNumber NVARCHAR(50) NULL,
        
        -- البطاقة الطبية المرفقة (Medical ID)
        BloodType NVARCHAR(10) DEFAULT N'O+' CHECK (BloodType IN ('O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'Unknown')),
        ChronicConditions NVARCHAR(255) DEFAULT N'لا يوجد',
        Allergies NVARCHAR(255) DEFAULT N'لا يوجد',
        MedicalNotes NVARCHAR(500) DEFAULT N'لا توجد موانع طبية',
        
        PhotoURL NVARCHAR(500) NULL,
        IDCardPhotoURL NVARCHAR(500) NULL,
        SafetyRatingScore DECIMAL(5,2) DEFAULT 100.0,
        TotalTripsCount INT DEFAULT 0,
        TotalKilometersDriven DECIMAL(10,2) DEFAULT 0.0,
        CreatedAt DATETIME2 DEFAULT SYSDATETIME(),
        UpdatedAt DATETIME2 DEFAULT SYSDATETIME()
    );
    PRINT '✅ Table DriverProfiles created.';
END
GO

-- ============================================================================
-- 4. جدول المركبات (Vehicles)
-- ============================================================================
IF OBJECT_ID('dbo.Vehicles', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.Vehicles (
        VehicleID INT IDENTITY(1,1) PRIMARY KEY,
        DriverID INT NOT NULL FOREIGN KEY REFERENCES dbo.DriverProfiles(DriverID) ON DELETE CASCADE,
        PlateNumber NVARCHAR(50) NOT NULL UNIQUE,
        Make NVARCHAR(50) NOT NULL,           -- مثلا: تويوتا، نيسان، هيونداي
        Model NVARCHAR(50) NOT NULL,          -- مثلا: كورولا، صني، النترا
        ModelYear INT NOT NULL,
        Color NVARCHAR(30) NOT NULL,
        RegistrationCity NVARCHAR(50) DEFAULT N'القاهرة',
        InsurancePolicyNumber NVARCHAR(100) NULL,
        CreatedAt DATETIME2 DEFAULT SYSDATETIME()
    );
    PRINT '✅ Table Vehicles created.';
END
GO

-- ============================================================================
-- 5. جدول نقاط ووحدات النجدة والمرور (Najda & Traffic Police Units)
-- ============================================================================
IF OBJECT_ID('dbo.NajdaUnits', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.NajdaUnits (
        UnitID INT IDENTITY(1,1) PRIMARY KEY,
        UserID INT NULL UNIQUE FOREIGN KEY REFERENCES dbo.Users(UserID),
        UnitName NVARCHAR(150) NOT NULL,         -- مثلا: نجدة القاهرة - قطاع التحرير
        DepartmentType NVARCHAR(50) DEFAULT N'نجدة', -- نجدة، مرور، حماية مدنية
        City NVARCHAR(50) NOT NULL,
        District NVARCHAR(100) NOT NULL,
        Latitude DECIMAL(9,6) NOT NULL,
        Longitude DECIMAL(9,6) NOT NULL,
        CoverageRadiusKM DECIMAL(5,2) DEFAULT 25.0,
        HotlineNumber VARCHAR(20) NOT NULL,
        DirectPhone VARCHAR(20) NOT NULL,
        IsOnDuty BIT DEFAULT 1,
        AvailablePatrolsCount INT DEFAULT 5,
        CreatedAt DATETIME2 DEFAULT SYSDATETIME()
    );
    PRINT '✅ Table NajdaUnits created.';
END
GO

-- ============================================================================
-- 6. جدول المستشفيات ومراكز الطوارئ (Hospitals & Emergency Trauma Centers)
-- ============================================================================
IF OBJECT_ID('dbo.Hospitals', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.Hospitals (
        HospitalID INT IDENTITY(1,1) PRIMARY KEY,
        UserID INT NULL UNIQUE FOREIGN KEY REFERENCES dbo.Users(UserID),
        HospitalName NVARCHAR(150) NOT NULL,      -- مثلا: مستشفى الهلال للطوارئ
        City NVARCHAR(50) NOT NULL,
        District NVARCHAR(100) NOT NULL,
        Latitude DECIMAL(9,6) NOT NULL,
        Longitude DECIMAL(9,6) NOT NULL,
        EmergencyPhone VARCHAR(20) NOT NULL,
        AmbulanceDirectPhone VARCHAR(20) NOT NULL,
        TraumaLevel INT DEFAULT 1 CHECK (TraumaLevel BETWEEN 1 AND 4), -- 1: مجمع طوارئ وإصابات كبرى
        AvailableEmergencyBeds INT DEFAULT 15,
        HasBloodBank BIT DEFAULT 1,
        HasICU BIT DEFAULT 1,
        IsAcceptingEmergencies BIT DEFAULT 1,
        CreatedAt DATETIME2 DEFAULT SYSDATETIME()
    );
    PRINT '✅ Table Hospitals created.';
END
GO

-- ============================================================================
-- 7. جدول سجلات الحوادث المركزية (Accident & Incident Records)
-- ============================================================================
IF OBJECT_ID('dbo.AccidentRecords', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.AccidentRecords (
        IncidentID INT IDENTITY(1,1) PRIMARY KEY,
        IncidentCode VARCHAR(50) NOT NULL UNIQUE, -- e.g. ACC-2026-0001
        
        -- روابط أطراف الحادث (إن وجدت)
        DriverID INT NULL FOREIGN KEY REFERENCES dbo.DriverProfiles(DriverID),
        VehicleID INT NULL FOREIGN KEY REFERENCES dbo.Vehicles(VehicleID),
        AssignedNajdaUnitID INT NULL FOREIGN KEY REFERENCES dbo.NajdaUnits(UnitID),
        DestinationHospitalID INT NULL FOREIGN KEY REFERENCES dbo.Hospitals(HospitalID),
        
        -- التوقيت والموقع
        IncidentDate DATE NOT NULL DEFAULT CAST(GETDATE() AS DATE),
        IncidentTime TIME NOT NULL DEFAULT CAST(GETDATE() AS TIME),
        LocationName NVARCHAR(255) NOT NULL,
        RoadName NVARCHAR(150) NULL,
        City NVARCHAR(50) NOT NULL DEFAULT N'القاهرة',
        Latitude DECIMAL(9,6) NOT NULL,
        Longitude DECIMAL(9,6) NOT NULL,
        
        -- تفاصيل الحادث والخطورة
        IncidentType NVARCHAR(100) NOT NULL,    -- تصادم مركبات، انقلاب، دهس، حريق، انحراف مفاجئ
        SeverityLevel NVARCHAR(50) NOT NULL CHECK (SeverityLevel IN (N'Minor', N'Moderate', N'Severe', N'Fatal')),
        RiskScore DECIMAL(5,2) DEFAULT 50.0,
        
        -- الضحايا والخسائر
        CasualtiesCount INT DEFAULT 0,          -- عدد المصابين
        FatalitiesCount INT DEFAULT 0,          -- عدد الوفيات
        VehiclesInvolvedCount INT DEFAULT 1,    -- عدد المركبات المشتركة
        
        -- الأسباب المرصودة (ADAS & Investigation)
        PrimaryCause NVARCHAR(150) NOT NULL,    -- نعاس، سرعة زائدة، استخدام هاتف، انفجار إطار
        ADAS_Driver_Status NVARCHAR(100) NULL,  -- Drowsy, Distracted, Normal, Fainting
        EAR_Value DECIMAL(4,3) NULL,            -- نسبة فتح العين المسجلة
        MAR_Value DECIMAL(4,3) NULL,            -- نسبة التثاؤب المسجلة
        
        -- حالة الطقس والطريق أثناء الحادث
        WeatherCondition NVARCHAR(50) DEFAULT N'Sunny',
        Temperature_C DECIMAL(4,1) NULL,
        RoadSpeedLimit INT NULL,
        EstimatedSpeedAtImpact INT NULL,
        
        -- التوثيق والصور
        SnapshotURL NVARCHAR(500) NULL,
        InvestigationNotes NVARCHAR(MAX) NULL,
        
        -- حالة البلاغ والتعامل
        Status NVARCHAR(50) DEFAULT N'Open' CHECK (Status IN (N'Open', N'Under Investigation', N'Resolved', N'Archived')),
        ResolvedAt DATETIME2 NULL,
        CreatedAt DATETIME2 DEFAULT SYSDATETIME()
    );
    
    CREATE INDEX IX_AccidentRecords_Date ON dbo.AccidentRecords(IncidentDate);
    CREATE INDEX IX_AccidentRecords_City ON dbo.AccidentRecords(City);
    CREATE INDEX IX_AccidentRecords_Severity ON dbo.AccidentRecords(SeverityLevel);
    PRINT '✅ Table AccidentRecords created.';
END
GO

-- ============================================================================
-- 8. جدول بلاغات الطوارئ اللحظية واستغاثات SOS (Live Emergency Dispatches)
-- ============================================================================
IF OBJECT_ID('dbo.EmergencyDispatches', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.EmergencyDispatches (
        DispatchID INT IDENTITY(1,1) PRIMARY KEY,
        DispatchCode VARCHAR(50) NOT NULL UNIQUE, -- e.g. SOS-179580...
        DriverID INT NULL FOREIGN KEY REFERENCES dbo.DriverProfiles(DriverID),
        AssignedNajdaUnitID INT NULL FOREIGN KEY REFERENCES dbo.NajdaUnits(UnitID),
        DestinationHospitalID INT NULL FOREIGN KEY REFERENCES dbo.Hospitals(HospitalID),
        
        TriggerType VARCHAR(30) NOT NULL CHECK (TriggerType IN ('FAINTING', 'MANUAL_SOS', 'COLLISION_DETECTED')),
        DriverState NVARCHAR(50) DEFAULT N'Drowsy',
        EAR_Reading DECIMAL(4,3) NULL,
        Latitude DECIMAL(9,6) NOT NULL,
        Longitude DECIMAL(9,6) NOT NULL,
        GoogleMapsLink NVARCHAR(500) NOT NULL,
        
        SnapshotURL NVARCHAR(500) NULL,
        ReportText NVARCHAR(MAX) NOT NULL,
        IsTestMode BIT DEFAULT 1,
        Status NVARCHAR(50) DEFAULT N'PENDING' CHECK (Status IN ('PENDING', 'ACCEPTED_BY_NAJDA', 'PATROL_EN_ROUTE', 'HOSPITAL_ROUTED', 'RESOLVED', 'CANCELLED')),
        
        TriggeredAt DATETIME2 DEFAULT SYSDATETIME(),
        AcknowledgedAt DATETIME2 NULL,
        ResolvedAt DATETIME2 NULL
    );
    CREATE INDEX IX_EmergencyDispatches_Status ON dbo.EmergencyDispatches(Status);
    PRINT '✅ Table EmergencyDispatches created.';
END
GO

-- ============================================================================
-- 9. جدول الرحلات وسجل الـ ADAS للسائقين (Trips & Safety Telemetry)
-- ============================================================================
IF OBJECT_ID('dbo.Trips', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.Trips (
        TripID INT IDENTITY(1,1) PRIMARY KEY,
        DriverID INT NOT NULL FOREIGN KEY REFERENCES dbo.DriverProfiles(DriverID),
        VehicleID INT NULL FOREIGN KEY REFERENCES dbo.Vehicles(VehicleID),
        StartLocation NVARCHAR(200) NOT NULL,
        EndLocation NVARCHAR(200) NOT NULL,
        StartLat DECIMAL(9,6) NOT NULL,
        StartLon DECIMAL(9,6) NOT NULL,
        EndLat DECIMAL(9,6) NOT NULL,
        EndLon DECIMAL(9,6) NOT NULL,
        DistanceKM DECIMAL(8,2) DEFAULT 0.0,
        DurationMinutes INT DEFAULT 0,
        TripSafetyScore INT DEFAULT 100,
        DrowsyAlertsCount INT DEFAULT 0,
        DistractionAlertsCount INT DEFAULT 0,
        PhoneUsageAlertsCount INT DEFAULT 0,
        StartedAt DATETIME2 DEFAULT SYSDATETIME(),
        EndedAt DATETIME2 NULL
    );
    PRINT '✅ Table Trips created.';
END
GO

-- ============================================================================
-- 10. الجداول الداعمة المتوافقة مع سكريبتات TomTom والـ Data Engineering
-- ============================================================================
IF OBJECT_ID('dbo.Locations', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.Locations (
        LocationID INT IDENTITY(1,1) PRIMARY KEY,
        LocationName NVARCHAR(150) NOT NULL,
        City NVARCHAR(50) NOT NULL,
        Latitude DECIMAL(9,6) NOT NULL,
        Longitude DECIMAL(9,6) NOT NULL,
        CreatedDate DATETIME2 DEFAULT SYSDATETIME()
    );
    PRINT '✅ Table Locations created.';
END
GO

IF OBJECT_ID('dbo.Traffic_Logs', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.Traffic_Logs (
        LogID BIGINT IDENTITY(1,1) PRIMARY KEY,
        LocationID INT FOREIGN KEY REFERENCES dbo.Locations(LocationID),
        CurrentSpeed INT NOT NULL,
        NormalSpeed INT NOT NULL,
        TrafficStatus NVARCHAR(50) NOT NULL,
        RecordedAt DATETIME2 DEFAULT SYSDATETIME()
    );
    CREATE INDEX IX_TrafficLogs_RecordedAt ON dbo.Traffic_Logs(RecordedAt);
    PRINT '✅ Table Traffic_Logs created.';
END
GO

IF OBJECT_ID('dbo.WeatherData', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.WeatherData (
        Weather_ID INT IDENTITY(1,1) PRIMARY KEY,
        City_Name NVARCHAR(50) NOT NULL,
        Weather_DateHour DATETIME2 NOT NULL,
        Temperature_C FLOAT,
        Humidity_Pct INT,
        Wind_Speed_ms FLOAT,
        Weather_Condition NVARCHAR(100),
        Record_Insertion_Time DATETIME2 DEFAULT SYSDATETIME()
    );
    PRINT '✅ Table WeatherData created.';
END
GO

-- ============================================================================
-- 11. البيانات الأولية التجريبية (Initial Seed Data)
-- ============================================================================

-- أ. مستخدم الأدمن العام
IF NOT EXISTS (SELECT 1 FROM dbo.Users WHERE Username = 'admin')
BEGIN
    INSERT INTO dbo.Users (Username, Email, Phone, PasswordHash, Role)
    VALUES ('admin', 'admin@egyptmobility.gov.eg', '01000000000', '$2b$12$e6xUvhT9sMvV7pU19h7vIeYq9F3b5O5tS/yv1gZ6M7kK6y7.sample', 'ADMIN');
END

-- ب. مستخدم وسائق تجريبي (فارس علي)
IF NOT EXISTS (SELECT 1 FROM dbo.Users WHERE Username = 'driver_fares')
BEGIN
    INSERT INTO dbo.Users (Username, Email, Phone, PasswordHash, Role)
    VALUES ('driver_fares', 'eng.fares221199@gmail.com', '01009614120', '$2b$12$samplepasswordhashfordriverfares', 'DRIVER');
    
    DECLARE @DriverUserID INT = SCOPE_IDENTITY();
    
    INSERT INTO dbo.DriverProfiles (
        UserID, FullName, NationalID, DriverPhone, EmergencyContactPhone, 
        BloodType, ChronicConditions, Allergies, MedicalNotes, SafetyRatingScore
    ) VALUES (
        @DriverUserID, N'فارس علي (سائق معتمد)', '30303031805632', '01009614120', '01009614120',
        N'A+', N'لا يوجد', N'بنسلين', N'حساسية من البنسلين ومشتقاته', 94.5
    );
    
    DECLARE @NewDriverID INT = SCOPE_IDENTITY();
    
    INSERT INTO dbo.Vehicles (DriverID, PlateNumber, Make, Model, ModelYear, Color, RegistrationCity)
    VALUES (@NewDriverID, N'ط ر ق 1234', N'Toyota', N'Corolla', 2024, N'فضي ميتاليك', N'القاهرة');
END

-- ج. نقاط النجدة والمرور
IF NOT EXISTS (SELECT 1 FROM dbo.NajdaUnits WHERE UnitName = N'نجدة القاهرة - قطاع التحرير ووسط البلد')
BEGIN
    INSERT INTO dbo.NajdaUnits (UnitName, DepartmentType, City, District, Latitude, Longitude, CoverageRadiusKM, HotlineNumber, DirectPhone, AvailablePatrolsCount)
    VALUES 
    (N'نجدة القاهرة - قطاع التحرير ووسط البلد', N'نجدة', N'القاهرة', N'وسط البلد', 30.0444, 31.2357, 15.0, '122', '01150878357', 6),
    (N'نجدة الجيزة - قطاع الدائري والمحور', N'مرور الطرق السريعة', N'الجيزة', N'الطريق الدائري', 30.0131, 31.2089, 25.0, '122', '01150878357', 8),
    (N'مرور طريق الإسكندرية الصحراوي', N'مرور الطرق السريعة', N'الإسكندرية', N'بوابات الصحراوي', 30.9833, 29.8667, 40.0, '128', '01150878357', 4);
END

-- د. المستشفيات ومراكز الطوارئ الكبرى
IF NOT EXISTS (SELECT 1 FROM dbo.Hospitals WHERE HospitalName = N'مستشفى الهلال للطوارئ والجراحة')
BEGIN
    INSERT INTO dbo.Hospitals (HospitalName, City, District, Latitude, Longitude, EmergencyPhone, AmbulanceDirectPhone, TraumaLevel, AvailableEmergencyBeds, HasBloodBank, HasICU)
    VALUES 
    (N'مستشفى الهلال للطوارئ والجراحة', N'القاهرة', N'وسط البلد', 30.0560, 31.2420, '0225750000', '123', 1, 18, 1, 1),
    (N'مستشفى قصر العيني الفرنساوي للطوارئ', N'القاهرة', N'المنيل', 30.0305, 31.2290, '0223654000', '123', 1, 24, 1, 1),
    (N'مجمع معهد ناصر الطبي للطوارئ', N'القاهرة', N'شبرا', 30.0900, 31.2400, '0224320000', '123', 1, 30, 1, 1);
END

-- هـ. سجلات حوادث نموذجية واقعية (Accident Records Seed)
IF NOT EXISTS (SELECT 1 FROM dbo.AccidentRecords WHERE IncidentCode = 'ACC-2026-0001')
BEGIN
    INSERT INTO dbo.AccidentRecords (
        IncidentCode, LocationName, RoadName, City, Latitude, Longitude,
        IncidentType, SeverityLevel, RiskScore, CasualtiesCount, FatalitiesCount,
        VehiclesInvolvedCount, PrimaryCause, ADAS_Driver_Status, EAR_Value, MAR_Value,
        WeatherCondition, Temperature_C, EstimatedSpeedAtImpact, Status, InvestigationNotes
    ) VALUES 
    (
        'ACC-2026-0001', N'أعلى كوبري 6 أكتوبر - اتجاه الجيزة', N'كوبري 6 أكتوبر', N'القاهرة', 30.0520, 31.2380,
        N'تصادم متتابع (Rear-End)', N'Moderate', 68.0, 3, 0,
        2, N'نعاس مفاجئ وتشتت السائق', N'Drowsy', 0.14, 0.45,
        N'Foggy', 18.5, 45, N'Resolved', N'تم التدخل السريع بواسطة نجدة وسط البلد وتوجيه المصابين لمستشفى الهلال.'
    ),
    (
        'ACC-2026-0002', N'الطريق الدائري - مخرج التجمع الخامس', N'الطريق الدائري', N'القاهرة', 30.0050, 31.4250,
        N'انحراف مفاجئ واصطدام بالحاجز الخرساني', N'Severe', 88.5, 2, 0,
        1, N'استخدام الهاتف والانشغال عن الطريق', N'Distracted', 0.26, 0.12,
        N'Sunny', 29.0, 95, N'Under Investigation', N'سجل نظام ADAS استخدام هاتف محمول لأكثر من 4 ثوانٍ متصلة قبل الاصطدام.'
    ),
    (
        'ACC-2026-0003', N'طريق الإسكندرية الصحراوي - كم 84', N'طريق الإسكندرية الصحراوي', N'الإسكندرية', 30.4500, 30.5000,
        N'انقلاب مركبة نقل خفيف', N'Minor', 45.0, 1, 0,
        1, N'انفجار إطار مع هبوب رياح', N'Normal', 0.28, 0.15,
        N'Stormy', 22.0, 70, N'Resolved', N'تم سحب المركبة وإعادة فتح حركة السير بالكامل.'
    );
END
GO

PRINT '🎉 =========================================================';
PRINT '✅ تم إنشاء وتجهيز مخطط قاعدة البيانات بالكامل على SQL Server!';
PRINT '🎉 =========================================================';
