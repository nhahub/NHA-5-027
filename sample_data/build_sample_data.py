"""
Builds an anonymized sample-data folder for Egypt IMERS (EgyptTrafficDB).

Usage:
  python build_sample_data.py --sqlite DB/EgyptTrafficDB_local.sqlite \
      --dispatches emergency_dispatches.jsonl --driver-profile driver_profile.json \
      --out sample_data

Real rows from the local SQLite DB are sampled and scrubbed (names, phones, national IDs,
emails, password hashes, precise GPS of non-public places). Tables that exist only in
SQL Server (Locations, Traffic_Logs, WeatherData, Historical_Incidents_ADAS) have no
local data, so small SYNTHETIC samples that match the schema are generated.
"""
import argparse, csv, json, os, random, re, sqlite3
from datetime import datetime, timedelta

# ---- scrubbing ---------------------------------------------------------------
LITERALS = [
    ("eng.fares.elsheikh221199@gmail.com", "driver@example.com"),
    ("ng.fares.elsheikh221199@gmail.com", "driver@example.com"),
    ("eng.fares221199@gmail.com", "driver@example.com"),
    ("najda.test@egyptmobility.local", "najda@example.com"),
    ("30303031805632", "29900000000000"),
    ("29901011234567", "29900000000000"),
    ("01009614120", "01000000001"),
    ("01012345678", "01000000001"),
    ("01150878357", "01000000003"),
    ("0109614120", "01000000003"),
    ("فارس علي (سائق تجريبي)", "سائق تجريبي"),
    ("فارس علي (سائق معتمد)", "سائق تجريبي"),
    ("فارس علي", "سائق تجريبي"),
    ("أحمد علي", "سائق تجريبي"),
    ("مسعف أحمد محمود", "مسعف تجريبي 1"),
    ("مسعف كريم عادل", "مسعف تجريبي 2"),
    ("fares", "driver_sample"),
]
PHONE_RE = re.compile(r"010096141\d\d")  # any number next to the real one
EMAIL_RE = re.compile(r"[\w.+-]+@egyptmobility\.gov\.eg")
COORD_RE = re.compile(r"(?<![\d.])(\d{2}\.\d{2})\d{2,}")  # 31.110951 -> 31.11
HASH = "$2b$12$SAMPLE_HASH_NOT_A_REAL_PASSWORD"


def scrub(v):
    if not isinstance(v, str):
        return v
    for a, b in LITERALS:
        v = v.replace(a, b)
    v = PHONE_RE.sub("01000000004", v)
    v = EMAIL_RE.sub(lambda m: m.group(0).split("@")[0] + "@example.com", v)
    return COORD_RE.sub(r"\1", v) if "maps.google" in v or "الموقع" in v else v


def scrub_text_coords(v):
    return COORD_RE.sub(r"\1", v) if isinstance(v, str) else v


def rnd(x, n=2):
    return round(x, n) if isinstance(x, (int, float)) else x


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"  {os.path.basename(path)}: {len(rows)} rows")


# ---- real (scrubbed) samples ---------------------------------------------------
def sample_sqlite(db_path, out):
    c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row

    def rows(sql):
        return [dict(r) for r in c.execute(sql)]

    # public places keep exact coordinates; private/incident ones are rounded (~1 km)
    def clean(rs, coord_cols=(), extra=None):
        out_rows = []
        for r in rs:
            r = {k: scrub(v) for k, v in r.items()}
            for k in coord_cols:
                r[k] = rnd(r[k])
            if extra:
                extra(r)
            out_rows.append(r)
        return out_rows

    def users(r):
        r["password_hash"] = HASH
        if r["role"] == "DRIVER":
            r["username"] = "driver_sample"
        r["last_login"] = None
        if r["phone"] == "01000000003":  # najda phone, keep role-based fakes distinct
            r["phone"] = "01000000003"

    write_csv(f"{out}/users.csv", clean(rows("select * from users order by id"), extra=users))

    def driver(r):
        r["full_name"] = "سائق تجريبي"
        r["emergency_contact_phone"] = "01000000002"

    write_csv(f"{out}/driver_profiles.csv", clean(rows("select * from driver_profiles"), extra=driver))
    write_csv(f"{out}/vehicles.csv",
              [{**r, "plate_number": "أ ب ج 1234"} for r in clean(rows("select * from vehicles"))])
    write_csv(f"{out}/najda_units.csv", clean(rows("select * from najda_units order by id")))
    write_csv(f"{out}/hospitals.csv", clean(rows("select * from hospitals order by id")))

    def amb(r):
        r["phone"] = "0120000010" + str(r["id"])

    write_csv(f"{out}/ambulance_units.csv",
              clean(rows("select * from ambulance_units"), ("latitude", "longitude"), amb))
    write_csv(f"{out}/ambulance_missions.csv", clean(rows("select * from ambulance_missions")))

    # accidents: 3 seeded + 5 spread across the rest
    acc = rows("select * from accident_records order by id")
    seed, rest = acc[:3], acc[3:]
    step = max(1, len(rest) // 5)
    pick = seed + rest[::step][:5]
    write_csv(f"{out}/accident_records.csv", clean(pick, ("latitude", "longitude")))

    trips = rows("select * from trips order by id")
    write_csv(f"{out}/trips.csv",
              clean(trips[:5], ("start_lat", "start_lon", "end_lat", "end_lon")))


def sample_dispatches(src, out, n_per_type=2):
    by_type = {}
    for line in open(src, encoding="utf-8"):
        line = line.strip()
        if line:
            d = json.loads(line)
            by_type.setdefault(d["trigger_type"], []).append(d)
    chosen = []
    for t, items in by_type.items():
        # prefer the newest rows: they include medical card + assigned unit/hospital fields
        chosen += items[-n_per_type:]
    chosen.sort(key=lambda d: d["timestamp"])
    with open(f"{out}/emergency_dispatches.sample.jsonl", "w", encoding="utf-8") as f:
        for d in chosen:
            d = {k: (rnd(v) if k in ("lat", "lon") else v) for k, v in d.items()}
            d = {k: scrub_text_coords(scrub(v)) if isinstance(v, str) else v for k, v in d.items()}
            d["maps_link"] = f"https://maps.google.com/?q={d['lat']:.2f},{d['lon']:.2f}"
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"  emergency_dispatches.sample.jsonl: {len(chosen)} rows")


def sample_driver_profile(src, out):
    d = json.load(open(src, encoding="utf-8"))
    d.update(full_name="سائق تجريبي", national_id="29900000000000",
             driver_phone="01000000001", family_phone="01000000002", najda_phone="01000000003",
             driver_email="driver@example.com", najda_email="najda@example.com")
    json.dump(d, open(f"{out}/driver_profile.sample.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("  driver_profile.sample.json")


# ---- synthetic samples (SQL Server-only tables) -----------------------------------
def synthetic(out):
    rng = random.Random(42)
    locs = [
        ("كوبري 6 أكتوبر - اتجاه الجيزة", "Cairo", 30.0520, 31.2380),
        ("الطريق الدائري - مخرج التجمع الخامس", "Cairo", 30.0050, 31.4250),
        ("كورنيش النيل - المعادي", "Cairo", 29.9602, 31.2569),
        ("ميدان رمسيس", "Cairo", 30.0626, 31.2467),
        ("محور 26 يوليو - الدقي", "Giza", 30.0380, 31.2000),
        ("طريق الإسكندرية الصحراوي - كم 84", "Alexandria", 30.4500, 30.5000),
        ("كورنيش الإسكندرية - سيدي جابر", "Alexandria", 31.2216, 29.9383),
        ("طريق الجيش - كفر الشيخ", "Kafr El-Sheikh", 31.11, 30.94),
    ]
    write_csv(f"{out}/synthetic/Locations.csv", [
        dict(LocationID=i + 1, LocationName=n, City=c, Latitude=la, Longitude=lo,
             CreatedDate="2026-11-27 20:00:00") for i, (n, c, la, lo) in enumerate(locs)])

    base = datetime(2026, 11, 28, 6, 0)
    logs = []
    for h in range(0, 24, 3):
        for i, (_, _, _, _) in enumerate(locs):
            normal = rng.choice([60, 70, 80, 90])
            rush = h in (6, 15, 18)
            cur = max(8, int(normal * (rng.uniform(.25, .6) if rush else rng.uniform(.75, 1.0))))
            ratio = cur / normal
            st = "Heavy" if ratio < .4 else "Moderate" if ratio < .7 else "Free Flow"
            logs.append(dict(LogID=len(logs) + 1, LocationID=i + 1, CurrentSpeed=cur,
                             NormalSpeed=normal, TrafficStatus=st,
                             RecordedAt=(base + timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S")))
    write_csv(f"{out}/synthetic/Traffic_Logs.csv", logs)

    conds = ["Clear", "Sunny", "Foggy", "Cloudy", "Stormy"]
    wx = []
    for city in ("Cairo", "Giza", "Alexandria", "Kafr El-Sheikh"):
        t0 = {"Cairo": 21, "Giza": 21, "Alexandria": 19, "Kafr El-Sheikh": 18}[city]
        for h in range(0, 24, 4):
            wx.append(dict(Weather_ID=len(wx) + 1, City_Name=city,
                           Weather_DateHour=(base.replace(hour=0) + timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S"),
                           Temperature_C=round(t0 + 5 * (1 if 8 <= h <= 16 else -1) * rng.random(), 1),
                           Humidity_Pct=rng.randint(40, 85), Wind_Speed_ms=round(rng.uniform(1, 9), 1),
                           Weather_Condition=rng.choice(conds),
                           Record_Insertion_Time="2026-11-28 23:59:00"))
    write_csv(f"{out}/synthetic/WeatherData.csv", wx)

    types = ["تصادم متتابع", "انقلاب", "انحراف مفاجئ", "اصطدام بحاجز"]
    sev = ["Minor", "Moderate", "Severe"]
    causes = ["نعاس", "استخدام الهاتف", "سرعة زائدة", "انفجار إطار"]
    adas = {"نعاس": "Drowsy", "استخدام الهاتف": "Distracted", "سرعة زائدة": "Normal", "انفجار إطار": "Normal"}
    hist = []
    for i in range(15):
        cause = rng.choice(causes)
        d = datetime(2026, 1, 1) + timedelta(days=rng.randint(0, 330), minutes=rng.randint(0, 1439))
        cur = rng.randint(10, 90)
        hist.append(dict(
            Incident_ID=f"HIST-{i + 1:04d}", Location_Name=rng.choice(locs)[0],
            Incident_Date=d.date().isoformat(), Incident_Time=d.strftime("%H:%M:%S"),
            Incident_Type=rng.choice(types), Severity=rng.choice(sev), Cause=cause,
            Road_Delay_Minutes=rng.randint(5, 120), ADAS_Driver_Status=adas[cause],
            Temperature_C=round(rng.uniform(12, 38), 1), Humidity_Pct=rng.randint(30, 90),
            Wind_Speed_ms=round(rng.uniform(0, 12), 1), Weather_Condition=rng.choice(conds),
            CurrentSpeed=cur, TrafficStatus="Heavy" if cur < 30 else "Moderate" if cur < 60 else "Free Flow"))
    write_csv(f"{out}/synthetic/Historical_Incidents_ADAS.csv", hist)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sqlite", required=True)
    ap.add_argument("--dispatches", required=True)
    ap.add_argument("--driver-profile", required=True)
    ap.add_argument("--out", default="sample_data")
    a = ap.parse_args()
    os.makedirs(f"{a.out}/synthetic", exist_ok=True)
    sample_sqlite(a.sqlite, a.out)
    sample_dispatches(a.dispatches, a.out)
    sample_driver_profile(a.driver_profile, a.out)
    synthetic(a.out)
