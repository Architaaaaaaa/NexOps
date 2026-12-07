import sqlite3
import pandas as pd
from config import DB_PATH

OPTIONAL = ["hvac_kwh", "lighting_kwh", "equipment_kwh", "other_kwh",
            "outdoor_temp", "occupancy_count"]
COLUMNS = ["facility_id", "timestamp", "electricity_usage", "water_usage"] + OPTIONAL

SCHEMA = """
CREATE TABLE IF NOT EXISTS facilities (
  facility_id INTEGER PRIMARY KEY, facility_name TEXT, facility_type TEXT, location TEXT);
CREATE TABLE IF NOT EXISTS energy_usage (
  energy_id INTEGER PRIMARY KEY AUTOINCREMENT,
  facility_id INTEGER REFERENCES facilities(facility_id),
  timestamp TEXT, electricity_usage REAL, water_usage REAL,
  hvac_kwh REAL, lighting_kwh REAL, equipment_kwh REAL, other_kwh REAL,
  outdoor_temp REAL, occupancy_count REAL,
  true_label INTEGER,
  UNIQUE(facility_id, timestamp));
CREATE TABLE IF NOT EXISTS alerts (
  alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
  facility_id INTEGER REFERENCES facilities(facility_id),
  source TEXT, alert_type TEXT, severity TEXT, created_at TEXT, message TEXT,
  UNIQUE(facility_id, source, alert_type, created_at, message));
CREATE TABLE IF NOT EXISTS assets (
  asset_id INTEGER PRIMARY KEY, facility_id INTEGER REFERENCES facilities(facility_id),
  asset_name TEXT, asset_type TEXT, status TEXT, install_date TEXT, life_years REAL);
CREATE TABLE IF NOT EXISTS asset_readings (
  asset_id INTEGER REFERENCES assets(asset_id), date TEXT,
  vibration REAL, temperature REAL, current REAL, runtime_hours REAL);
CREATE TABLE IF NOT EXISTS maintenance_records (
  maintenance_id INTEGER PRIMARY KEY AUTOINCREMENT, asset_id INTEGER REFERENCES assets(asset_id),
  issue_type TEXT, maintenance_date TEXT, status TEXT, priority TEXT);
CREATE TABLE IF NOT EXISTS occupancy_records (
  occupancy_id INTEGER PRIMARY KEY AUTOINCREMENT, facility_id INTEGER REFERENCES facilities(facility_id),
  zone TEXT, occupancy_count INTEGER, capacity INTEGER, timestamp TEXT);
CREATE TABLE IF NOT EXISTS access_logs (
  log_id INTEGER PRIMARY KEY AUTOINCREMENT, facility_id INTEGER REFERENCES facilities(facility_id),
  timestamp TEXT, person TEXT, role TEXT, zone TEXT, result TEXT, clearance INTEGER,
  required INTEGER, escorted INTEGER, source TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS security_events (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT, facility_id INTEGER REFERENCES facilities(facility_id),
  event_type TEXT, severity TEXT, timestamp TEXT, person TEXT, zone TEXT, detail TEXT);
"""

def connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.executescript(SCHEMA)
    return con

def query(sql, params=()):
    con = connect()
    try:
        return pd.read_sql_query(sql, con, params=params)
    finally:
        con.close()

def facilities():
    return query("SELECT * FROM facilities ORDER BY facility_id").to_dict("records")

def readings(fid):
    df = query("SELECT * FROM energy_usage WHERE facility_id=? ORDER BY timestamp", (fid,))
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    for c in ["electricity_usage", "water_usage", "true_label"] + OPTIONAL:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df

def validate(df):
    missing = [c for c in COLUMNS[:4] if c not in df.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    df = df.copy()
    for c in OPTIONAL + ["true_label"]:
        if c not in df.columns:
            df[c] = None
    n = len(df)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", format="mixed")
    for c in ["facility_id", "electricity_usage", "water_usage", "true_label"] + OPTIONAL:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=COLUMNS[:4])
    df = df[(df.electricity_usage >= 0) & (df.water_usage >= 0)]
    df = df.drop_duplicates(["facility_id", "timestamp"], keep="last")
    df["facility_id"] = df["facility_id"].astype(int)
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    return df[COLUMNS + ["true_label"]], n - len(df)

def insert_readings(df):
    cols = COLUMNS + ["true_label"]
    rows = df[cols].astype(object).where(df[cols].notna(), None).values.tolist()
    con = connect()
    with con:
        for fid in sorted(set(df.facility_id)):
            con.execute("INSERT OR IGNORE INTO facilities VALUES (?,?,?,?)",
                        (int(fid), f"Facility {fid}", "Uploaded", "Unknown"))
        con.executemany(f"INSERT OR REPLACE INTO energy_usage ({','.join(cols)}) "
                        f"VALUES ({','.join('?' * len(cols))})", rows)
    con.close()

def replace_alerts(fid, source, alerts):
    con = connect()
    with con:
        con.execute("DELETE FROM alerts WHERE facility_id=? AND source=?", (fid, source))
        con.executemany("INSERT OR IGNORE INTO alerts (facility_id,source,alert_type,severity,created_at,message) "
                        "VALUES (?,?,?,?,?,?)",
                        [(fid, source, a["alert_type"], a["severity"], a["created_at"], a["message"]) for a in alerts])
    con.close()


def execute(sql, rows):
    con = connect()
    with con:
        con.executemany(sql, rows)
    con.close()


def append(table, df):
    con = connect()
    with con:
        df.to_sql(table, con, if_exists="append", index=False)
    con.close()
