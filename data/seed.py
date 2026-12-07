import numpy as np
import pandas as pd
import database as db
from data import energy_data

ASSET_TYPES = [("Chiller", 15), ("Air Handling Unit", 12), ("Water Pump", 10), ("Elevator", 20),
               ("Diesel Generator", 18), ("Cooling Tower", 12)]
ZONES = {
    1: [("Office Floors", 450, 1), ("Meeting Rooms", 120, 1), ("Cafeteria", 180, 1), ("Server Room", 12, 3), ("Parking", 300, 1)],
    2: [("Lecture Halls", 600, 1), ("Library", 220, 1), ("Labs", 160, 2), ("Cafeteria", 200, 1), ("Server Room", 10, 3)],
    3: [("Wards", 260, 1), ("Outpatient", 180, 1), ("ICU", 40, 2), ("Pharmacy", 25, 3), ("Parking", 150, 1)],
}


def asset_history(rng, days, failing):
    onset = int(rng.integers(days - 55, days - 12)) if failing else days + 1
    rate = rng.uniform(0.012, 0.035)
    load = rng.uniform(0.9, 1.1)
    rows = []
    for d in range(days):
        wear = max(d - onset, 0) * rate
        rows.append(dict(vibration=2.2 * load + 2.4 * wear + rng.normal(0, 0.18),
                         temperature=55 * load + 16 * wear + rng.normal(0, 1.5),
                         current=30 * load + 6 * wear + rng.normal(0, 0.9),
                         runtime_hours=float(np.clip(rng.normal(14, 2), 4, 24)),
                         wear=wear))
    return pd.DataFrame(rows)


def seed_assets(rng, end):
    assets, readings, asset_id = [], [], 100
    dates = pd.date_range(end=end.normalize(), periods=90).strftime("%Y-%m-%d")
    for fid in ZONES:
        for i, (kind, life) in enumerate(ASSET_TYPES * 2):
            asset_id += 1
            age = rng.uniform(1, life * 0.95)
            installed = (end - pd.Timedelta(days=int(age * 365))).strftime("%Y-%m-%d")
            assets.append((asset_id, fid, f"{kind} {i // len(ASSET_TYPES) + 1}", kind, "Operational", installed, life))
            h = asset_history(rng, 90, i in (0, 2, 7)).drop(columns="wear").round(2)
            h["asset_id"], h["date"] = asset_id, dates
            readings.append(h)
    db.execute("INSERT INTO assets VALUES (?,?,?,?,?,?,?)", assets)
    db.append("asset_readings", pd.concat(readings))


def seed_occupancy(rng, end):
    rows = []
    for t in pd.date_range(end=end, periods=90 * 24, freq="h"):
        weekend, h = t.dayofweek >= 5, t.hour
        for fid, zones in ZONES.items():
            for name, cap, _ in zones:
                if fid == 3:
                    level = 0.45 + 0.35 * np.exp(-((h - 12) / 5) ** 2)
                else:
                    peak = 13 if name == "Cafeteria" else 14 if name == "Library" else 12
                    width = 1.8 if name == "Cafeteria" else 4.2
                    level = 0.02 + 0.76 * np.exp(-((h - peak) / width) ** 4) * (0.12 if weekend else 1)
                level *= rng.normal(1, 0.09)
                if 10 <= h <= 15 and not weekend and rng.random() < 0.012:
                    level *= 1.45
                rows.append((fid, name, int(np.clip(level, 0, 1.2) * cap), cap, str(t)))
    db.execute("INSERT INTO occupancy_records (facility_id,zone,occupancy_count,capacity,timestamp) VALUES (?,?,?,?,?)", rows)


def seed_access(rng, end):
    rows = []
    start = end - pd.Timedelta(days=30)
    for fid, zones in ZONES.items():
        def add(t, person, role, zone, result="Granted", clearance=None, escorted=1, source="Access Control", detail=""):
            required = dict((z[0], z[2]) for z in zones)[zone]
            if clearance is None:
                clearance = required
            rows.append((fid, str(t.floor("s")), person, role, zone, result, clearance, required, escorted, source, detail))

        def moment(low, high):
            day = start.normalize() + pd.Timedelta(days=int(rng.integers(1, 30)))
            return day + pd.Timedelta(seconds=int(rng.uniform(low, high) * 3600))

        for _ in range(1200):
            zone = zones[int(rng.integers(len(zones)))]
            visitor = rng.random() < 0.12
            person = f"VIS-{rng.integers(100, 200)}" if visitor else f"EMP-{rng.integers(1000, 1150)}"
            zone_name = zones[0][0] if visitor else zone[0]
            add(moment(8, 19), person, "Visitor" if visitor else "Employee", zone_name,
                "Denied" if rng.random() < 0.02 else "Granted")
        secure = [z[0] for z in zones if z[2] >= 2]
        for _ in range(4):
            t, p, z = moment(9, 18), f"EMP-{rng.integers(1000, 1150)}", str(rng.choice(secure))
            for k in range(int(rng.integers(3, 6))):
                add(t + pd.Timedelta(minutes=k * 2), p, "Employee", z, "Denied", clearance=1)
        for _ in range(5):
            add(moment(0, 4.5), f"EMP-{rng.integers(1000, 1150)}", "Employee", str(rng.choice(secure)))
        for _ in range(3):
            add(moment(9, 18), f"EMP-{rng.integers(1000, 1150)}", "Employee", str(rng.choice(secure)), clearance=1)
        for _ in range(3):
            add(moment(9, 18), f"VIS-{rng.integers(100, 200)}", "Visitor", str(rng.choice(secure)), escorted=0)
        for event in ["Tailgating", "Loitering", "Forced door", "Unattended object", "Tailgating"]:
            add(moment(0, 24), "Unknown", "Unknown", str(rng.choice(secure)), "Event", escorted=0,
                source="CCTV", detail=event)
    db.execute("INSERT INTO access_logs (facility_id,timestamp,person,role,zone,result,clearance,required,escorted,source,detail) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)


def seed_database(seed=42):
    count = energy_data.seed_database(seed)
    rng = np.random.default_rng(seed + 1)
    end = pd.Timestamp.now().floor("h")
    seed_assets(rng, end)
    seed_occupancy(rng, end)
    seed_access(rng, end)
    return count
