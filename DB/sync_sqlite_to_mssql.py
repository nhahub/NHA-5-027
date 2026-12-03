"""
سكربت الترحيل والمزامنة الكامل من SQLite المحلي إلى Microsoft SQL Server (Windows)
Egypt Intelligent Mobility & Emergency Response Platform (Egypt IMERS)

الاستخدام على Windows (من مجلد المشروع الرئيسي):
  1) تأكد من وجود ملف ModelAPI/.env يحتوي على:
       SQL_SERVER_HOST=127.0.0.1
       SQL_SERVER_PORT=1433
       SQL_SERVER_USER=sa
       SQL_SERVER_PASSWORD=YOUR_PASSWORD
       SQL_SERVER_DB=EgyptTrafficDB
  2) شغّل السكربت:
       python DB/sync_sqlite_to_mssql.py
     أو مرر البيانات مباشرة:
       python DB/sync_sqlite_to_mssql.py --host 127.0.0.1 --user sa --password YOUR_PASSWORD --db EgyptTrafficDB
"""

import argparse
import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MODEL_API_DIR = os.path.join(ROOT_DIR, "ModelAPI")
if MODEL_API_DIR not in sys.path:
    sys.path.insert(0, MODEL_API_DIR)

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(MODEL_API_DIR, ".env"))
except Exception:
    pass

import models_db  # noqa: E402


SYNC_ORDER = [
    (models_db.User, ["username"]),
    (models_db.DriverProfile, ["national_id"]),
    (models_db.Vehicle, ["plate_number"]),
    (models_db.NajdaUnit, ["unit_name"]),
    (models_db.Hospital, ["hospital_name"]),
    (models_db.AccidentRecord, ["incident_code"]),
    (models_db.EmergencyDispatch, ["dispatch_code"]),
    (models_db.Trip, []),
    (models_db.AmbulanceUnit, ["unit_code"]),
    (models_db.AmbulanceMission, []),
]


def build_mssql_url(host: str, port: str, user: str, password: str, db_name: str, driver: str) -> str:
    if driver == "pyodbc":
        odbc_drv = os.getenv("ODBC_DRIVER", "ODBC Driver 17 for SQL Server").replace(" ", "+")
        return f"mssql+pyodbc://{user}:{password}@{host}:{port}/{db_name}?driver={odbc_drv}&TrustServerCertificate=yes"
    return f"mssql+pymssql://{user}:{password}@{host}:{port}/{db_name}?charset=utf8"


def sync_all(mssql_url: str, sqlite_path: str):
    if not os.path.exists(sqlite_path):
        print(f"❌ لم يتم العثور على ملف SQLite المحلي: {sqlite_path}")
        sys.exit(1)

    src_engine = create_engine(f"sqlite:///{sqlite_path}", connect_args={"check_same_thread": False})
    dst_engine = create_engine(mssql_url, pool_pre_ping=True, connect_args={"login_timeout": 8, "timeout": 15})

    print("⏳ جاري اختبار الاتصال بسيرفر Microsoft SQL Server...")
    with dst_engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    print("✅ تم الاتصال بـ SQL Server بنجاح!")

    print("⏳ جاري إنشاء/التحقق من جميع الجداول (بما فيها ambulance_units و ambulance_missions)...")
    models_db.Base.metadata.create_all(bind=dst_engine)
    print("✅ جميع الجداول جاهزة على SQL Server.")

    SrcSession = sessionmaker(bind=src_engine)
    DstSession = sessionmaker(bind=dst_engine)
    src_db = SrcSession()
    dst_db = DstSession()

    try:
        for model_cls, unique_cols in SYNC_ORDER:
            tbl_name = model_cls.__tablename__
            rows = src_db.query(model_cls).order_by(model_cls.id.asc()).all()
            if not rows:
                print(f"⚪ {tbl_name}: 0 صفوف (فارغ)")
                continue

            col_names = [c.name for c in model_cls.__table__.columns]
            inserted = 0
            skipped = 0

            with dst_engine.begin() as conn:
                conn.execute(text(f"SET IDENTITY_INSERT dbo.{tbl_name} ON"))
                try:
                    for row in rows:
                        row_id = getattr(row, "id")
                        exists = conn.execute(
                            text(f"SELECT 1 FROM dbo.{tbl_name} WHERE id = :id"),
                            {"id": row_id},
                        ).first()
                        if not exists and unique_cols:
                            for ucol in unique_cols:
                                uval = getattr(row, ucol, None)
                                if uval is not None:
                                    uexists = conn.execute(
                                        text(f"SELECT 1 FROM dbo.{tbl_name} WHERE {ucol} = :uval"),
                                        {"uval": uval},
                                    ).first()
                                    if uexists:
                                        exists = True
                                        break
                        if exists:
                            skipped += 1
                            continue

                        params = {col: getattr(row, col) for col in col_names}
                        cols_sql = ", ".join(col_names)
                        vals_sql = ", ".join(f":{col}" for col in col_names)
                        conn.execute(
                            text(f"INSERT INTO dbo.{tbl_name} ({cols_sql}) VALUES ({vals_sql})"),
                            params,
                        )
                        inserted += 1
                finally:
                    conn.execute(text(f"SET IDENTITY_INSERT dbo.{tbl_name} OFF"))

            print(f"✅ {tbl_name}: تم نقل {inserted} صف جديد | تم تخطي {skipped} موجود مسبقاً (الإجمالي المحلي: {len(rows)})")

        print("\n🎉 اكتمل ترحيل جميع الجداول والبيانات إلى SQL Server بنجاح!")
    finally:
        src_db.close()
        dst_db.close()


def main():
    parser = argparse.ArgumentParser(description="ترحيل بيانات Egypt IMERS من SQLite إلى Microsoft SQL Server")
    parser.add_argument("--host", default=os.getenv("SQL_SERVER_HOST", "127.0.0.1"))
    parser.add_argument("--port", default=os.getenv("SQL_SERVER_PORT", "1433"))
    parser.add_argument("--user", default=os.getenv("SQL_SERVER_USER", "sa"))
    parser.add_argument("--password", default=os.getenv("SQL_SERVER_PASSWORD", ""))
    parser.add_argument("--db", default=os.getenv("SQL_SERVER_DB", "EgyptTrafficDB"))
    parser.add_argument("--driver", choices=["pymssql", "pyodbc"], default="pymssql")
    parser.add_argument(
        "--sqlite",
        default=os.path.join(ROOT_DIR, "DB", "EgyptTrafficDB_local.sqlite"),
        help="مسار ملف SQLite المحلي",
    )
    args = parser.parse_args()

    if not args.password:
        print("❌ يرجى تمرير كلمة مرور SQL Server عبر --password أو وضعها في ModelAPI/.env (SQL_SERVER_PASSWORD)")
        sys.exit(1)

    mssql_url = os.getenv("DATABASE_URL") or build_mssql_url(
        args.host, args.port, args.user, args.password, args.db, args.driver
    )
    sync_all(mssql_url, args.sqlite)


if __name__ == "__main__":
    main()
