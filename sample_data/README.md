# Sample Data — Egypt IMERS (EgyptTrafficDB)

Small, **anonymized** sample of the project's data, safe to publish. Use it to understand the schema, demo the app, or seed a dev database.

## Contents

| File | Source | Rows | Notes |
|---|---|---|---|
| `users.csv` | local SQLite | 15 | all roles (ADMIN / DRIVER / NAJDA / HOSPITAL); hashes replaced |
| `driver_profiles.csv` | local SQLite | 1 | includes the medical ID card fields |
| `vehicles.csv` | local SQLite | 1 | |
| `najda_units.csv` | local SQLite | 4 | police / Najda units |
| `hospitals.csv` | local SQLite | 7 | emergency hospitals |
| `ambulance_units.csv`, `ambulance_missions.csv` | local SQLite | 2 + 2 | |
| `accident_records.csv` | local SQLite | 8 | 3 seeded + 5 SOS/witness-generated |
| `trips.csv` | local SQLite | 5 | ADAS trip safety telemetry |
| `emergency_dispatches.sample.jsonl` | dispatch log | 6 | FAINTING, MANUAL_SOS and WITNESS_REPORT examples |
| `driver_profile.sample.json` | driver profile payload | 1 | |
| `synthetic/Locations.csv` | **synthetic** | 8 | SQL Server table, no local data existed |
| `synthetic/Traffic_Logs.csv` | **synthetic** | 64 | TomTom-style speed logs |
| `synthetic/WeatherData.csv` | **synthetic** | 24 | |
| `synthetic/Historical_Incidents_ADAS.csv` | **synthetic** | 15 | |

Files in `synthetic/` are randomly generated to match the SQL Server schema and are not real observations.

## Anonymization

- Names, national IDs, phone numbers and emails are replaced with fake values (`01000000001`, `29900000000000`, `@example.com`).
- Password hashes are replaced by a placeholder; `last_login` is cleared.
- GPS coordinates of incidents, trips and ambulances are rounded to 2 decimals (~1 km). Hospital and Najda unit locations are public and kept exact.
- `is_test_mode` records stay as they are: all dispatches were produced in safe test mode.

## Regenerating

```bash
python sample_data/build_sample_data.py \
  --sqlite DB/EgyptTrafficDB_local.sqlite \
  --dispatches emergency_dispatches.jsonl \
  --driver-profile driver_profile.json \
  --out sample_data
```

CSV files are UTF-8 with BOM so Arabic text opens correctly in Excel.
