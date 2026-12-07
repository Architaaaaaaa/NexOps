import numpy as np
import pandas as pd
import database as db
from config import BASE, DB_PATH

SITES = [
    (1, "TechPark Tower A", "Corporate Office", "Bengaluru", 60, 600),
    (2, "City University Block", "University", "Pune", 45, 900),
    (3, "CareWell Hospital", "Hospital", "Hyderabad", 140, 450),
]

def reading(site, ts, rng):
    fid, _, kind, _, base, people = site
    h, weekend = ts.hour, ts.dayofweek >= 5
    if kind == "Hospital":
        occ = 0.45 + 0.45 * np.exp(-((h - 13) / 5) ** 2)
    else:
        occ = 0.02 + (0.9 * np.exp(-((h - 13) / 4.2) ** 4)) * (0.12 if weekend else 1)
    occ = float(np.clip(occ * rng.normal(1, 0.06), 0, 1))
    temp = 27 + 6 * np.sin((h - 9) / 24 * 2 * np.pi) + rng.normal(0, 1.2)
    hvac = base * (0.15 + 0.9 * occ + 0.045 * max(temp - 22, 0) * (0.3 + occ)) * rng.normal(1, 0.05)
    light = base * (0.07 + 0.5 * occ) * rng.normal(1, 0.05)
    if kind != "Hospital" and 19 <= h <= 22:
        light += base * 0.18
    equip = base * (0.20 + 0.35 * occ) * rng.normal(1, 0.05)
    other = base * 0.14 * rng.normal(1, 0.07)
    water = (150 + people * occ * 5.5) * rng.normal(1, 0.08)
    return dict(facility_id=fid, timestamp=ts, hvac_kwh=hvac, lighting_kwh=light,
                equipment_kwh=equip, other_kwh=other, outdoor_temp=temp,
                occupancy_count=round(occ * people), water_usage=water, true_label=0)

def inject(row, kind, rng):
    total = row["hvac_kwh"] + row["lighting_kwh"] + row["equipment_kwh"] + row["other_kwh"]
    extra = total * rng.uniform(0.15, 0.80)
    if kind == "hvac":
        row["hvac_kwh"] += extra
    elif kind == "lighting":
        row["lighting_kwh"] += extra
    elif kind == "equipment":
        row["equipment_kwh"] += extra
    else:
        row["water_usage"] *= rng.uniform(1.6, 3.5)
    row["true_label"] = 1

def generate(days=90, seed=42):
    rng = np.random.default_rng(seed)
    end = pd.Timestamp.now().floor("h")
    times = pd.date_range(end=end, periods=days * 24, freq="h")
    rows = []
    for site in SITES:
        site_rows = [reading(site, t, rng) for t in times]
        i = 0
        while i < len(site_rows):
            if rng.random() < 0.012:
                kind = rng.choice(["hvac", "lighting", "equipment", "water"])
                length = int(rng.integers(1, 7))
                for r in site_rows[i:i + length]:
                    inject(r, kind, rng)
                i += length + 1
            else:
                i += 1
        rows += site_rows
    df = pd.DataFrame(rows)
    df["electricity_usage"] = df[["hvac_kwh", "lighting_kwh", "equipment_kwh", "other_kwh"]].sum(axis=1)
    num = df.select_dtypes("number").columns
    df[num] = df[num].round(2)
    return df

def seed_database(seed=42):
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = db.connect()
    with con:
        con.executemany("INSERT INTO facilities VALUES (?,?,?,?)", [s[:4] for s in SITES])
    con.close()
    df, _ = db.validate(generate(seed=seed))
    db.insert_readings(df)
    df.drop(columns="true_label").to_csv(BASE / "data" / "sample_utility_data.csv", index=False)
    return len(df)

if __name__ == "__main__":
    print(f"Loaded {seed_database()} readings into {DB_PATH}")
