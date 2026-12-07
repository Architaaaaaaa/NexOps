from datetime import timedelta
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import KFold
import database as db
from config import *

PARTS = {"hvac_kwh": "HVAC", "lighting_kwh": "Lighting",
         "equipment_kwh": "Equipment", "other_kwh": "Other"}

def features(df):
    t = df["timestamp"].dt
    return pd.DataFrame({
        "hour": t.hour, "dow": t.dayofweek, "weekend": (t.dayofweek >= 5).astype(int),
        "temp": df["outdoor_temp"].fillna(0), "occ": df["occupancy_count"].fillna(0),
    }, index=df.index)

def model():
    return HistGradientBoostingRegressor(loss="absolute_error", max_iter=150,
                                         learning_rate=0.08, random_state=0)

def expected_values(X, y):
    out = np.zeros(len(y))
    for train, test in KFold(5, shuffle=True, random_state=0).split(X):
        out[test] = model().fit(X.iloc[train], y.iloc[train]).predict(X.iloc[test])
    return np.maximum(out, 0)

def robust_z(actual, expected):
    r = (actual - expected) / np.maximum(expected, np.median(expected) * 0.25 + 1e-6)
    mad = np.median(np.abs(r - np.median(r))) * 1.4826
    return (r - np.median(r)) / max(mad, 1e-6)

def detect(df):
    X = features(df)
    df["expected_kwh"] = expected_values(X, df["electricity_usage"])
    df["expected_water"] = expected_values(X, df["water_usage"])
    df["z_kwh"] = robust_z(df["electricity_usage"].values, df["expected_kwh"].values)
    df["z_water"] = robust_z(df["water_usage"].values, df["expected_water"].values)
    df["anomaly"] = (df.z_kwh.abs() > ANOMALY_Z) | (df.z_water.abs() > ANOMALY_Z)
    return df

def evaluate(df):
    d = df.dropna(subset=["true_label"])
    if d.empty:
        return None
    y, p = d.true_label.astype(bool), d.anomaly
    tp, fp = int((y & p).sum()), int((~y & p).sum())
    fn, tn = int((y & ~p).sum()), int((~y & ~p).sum())
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, samples=len(d),
                accuracy=(tp + tn) / len(d), precision=precision, recall=recall,
                f1=2 * precision * recall / (precision + recall) if precision + recall else 0,
                baseline_accuracy=float((~y).mean()))

def cause(row, typical):
    if abs(row.z_water) > ANOMALY_Z and abs(row.z_water) > abs(row.z_kwh):
        return "Water", ("spike - check for leaks or open valves" if row.z_water > 0 else "drop - check meter")
    if row.z_kwh < 0:
        return "Electricity", "unusual drop - check meter or outage"
    deltas = {n: row[c] - typical.loc[row.timestamp.hour, c] for c, n in PARTS.items() if pd.notna(row[c])}
    name = max(deltas, key=deltas.get) if deltas else "Electricity"
    return name, "consumption well above expected"

def alerts_for(df):
    typical = df.groupby(df.timestamp.dt.hour)[list(PARTS)].median()
    out = []
    for _, r in df[df.anomaly].iterrows():
        system, text = cause(r, typical)
        z = max(abs(r.z_kwh), abs(r.z_water))
        value = (f"{r.water_usage:.0f} L vs expected {r.expected_water:.0f} L" if system == "Water"
                 else f"{r.electricity_usage:.0f} kWh vs expected {r.expected_kwh:.0f} kWh")
        out.append(dict(alert_type=f"{system} anomaly", created_at=str(r.timestamp),
                        severity="High" if z > 8 else "Medium" if z > 5 else "Low",
                        message=f"{system} {text} ({value})"))
    return out

def waste_analysis(df):
    occ = df.occupancy_count
    idle = (occ < occ.max() * UNOCCUPIED_RATIO) if occ.notna().any() else pd.Series(False, index=df.index)
    waste = {}
    for col in ["hvac_kwh", "lighting_kwh"]:
        if idle.any() and df.loc[idle, col].notna().any():
            target = df.loc[idle, col].quantile(0.25)
            waste[col] = (df[col] - target).clip(lower=0).where(idle, 0).fillna(0)
        else:
            waste[col] = pd.Series(0.0, index=df.index)
    spike = (df.electricity_usage - df.expected_kwh).clip(lower=0).where(df.anomaly & (df.z_kwh > 0), 0)
    df["avoidable_kwh"] = np.maximum(spike, waste["hvac_kwh"] + waste["lighting_kwh"])
    return idle, waste, spike

def hvac_analysis(df):
    d = df.dropna(subset=["hvac_kwh", "outdoor_temp"])
    if d.empty:
        return None
    cooling = (d.outdoor_temp - 22).clip(lower=0)
    end = d.timestamp.max()
    recent = d.timestamp > end - timedelta(days=14)
    prior = (d.timestamp <= end - timedelta(days=14)) & (d.timestamp > end - timedelta(days=42))
    def intensity(mask):
        return d.loc[mask, "hvac_kwh"].sum() / max((cooling[mask] + 5).sum(), 1)
    change = (intensity(recent) / intensity(prior) - 1) * 100 if prior.any() else 0.0
    share = d.hvac_kwh.sum() / d.electricity_usage.sum() * 100
    return dict(share_pct=share, intensity=intensity(recent), change_pct=change,
                status="Degrading" if change > 8 else "Watch" if change > 3 else "Stable")

def lighting_schedule(df):
    d = df.dropna(subset=["lighting_kwh", "occupancy_count"])
    if d.empty:
        return []
    weekday = d[d.timestamp.dt.dayofweek < 5]
    g = weekday.groupby(weekday.timestamp.dt.hour)[["occupancy_count", "lighting_kwh"]].median()
    peak_occ, peak_light = g.occupancy_count.max() or 1, g.lighting_kwh.max()
    rows = []
    for hour, r in g.iterrows():
        ratio = r.occupancy_count / peak_occ
        level = 15 if ratio < 0.10 else 40 if ratio < 0.35 else 70 if ratio < 0.70 else 100
        target = peak_light * level / 100
        rows.append(dict(hour=int(hour), occupancy_pct=round(ratio * 100), level=level,
                         current_kwh=round(r.lighting_kwh, 1), target_kwh=round(min(target, r.lighting_kwh), 1)))
    return rows

def fit_forecast(hist, future_times):
    def X(ts):
        t = pd.Series(ts).dt
        return pd.DataFrame({"hour": t.hour, "dow": t.dayofweek, "weekend": (t.dayofweek >= 5).astype(int)})
    clean = hist[~hist.anomaly]
    return np.maximum(model().fit(X(clean.timestamp.values), clean.electricity_usage).predict(X(future_times)), 0)

def forecast(df, days=7):
    end = df.timestamp.max()
    cut = end - timedelta(days=days)
    train, test = df[df.timestamp <= cut], df[(df.timestamp > cut) & ~df.anomaly]
    mape = None
    if len(train) > 168 and len(test):
        pred = fit_forecast(train, test.timestamp.values)
        actual = test.electricity_usage.values
        mape = float(np.mean(np.abs(actual - pred) / np.maximum(actual, 1)) * 100)
    future = pd.date_range(end + timedelta(hours=1), periods=days * 24, freq="h")
    pred = pd.Series(fit_forecast(df, future.values), index=future)
    daily = pred.groupby(pred.index.date).sum()
    return dict(total_kwh=float(pred.sum()), peak_kw=float(pred.max()), peak_at=str(pred.idxmax()),
                mape=mape, hourly=[[str(t), round(v, 1)] for t, v in pred.items()],
                daily=[[str(d), round(v)] for d, v in daily.items()])

def recommendations(df, idle, waste, spike, hvac, schedule):
    days = max(len(df) / 24, 1)
    monthly = 30 / days
    recs = []
    def add(title, action, kwh=0.0, water=0.0, priority=None):
        saving = kwh * TARIFF_PER_KWH + water * WATER_COST_PER_L
        recs.append(dict(title=title, action=action, kwh=round(kwh), water_l=round(water),
                         saving=round(saving), co2=round(kwh * CO2_KG_PER_KWH),
                         priority=priority or ("High" if saving > 20000 else "Medium" if saving > 5000 else "Low")))
    h = waste["hvac_kwh"].sum() * monthly
    if h > 50:
        add("Set back HVAC in unoccupied hours",
            f"Raise setpoints and run air handlers on occupancy. {int(idle.sum())} unoccupied hours were seen in {days:.0f} days.", h * 0.7)
    cut = sum(r["current_kwh"] - r["target_kwh"] for r in schedule) * 22
    if cut > 50:
        low = [r["hour"] for r in schedule if r["level"] <= 15]
        add("Apply occupancy-based lighting schedule",
            "Dim to the levels in the schedule table" + (f"; night mode from {', '.join(f'{x:02d}h' for x in low)}." if low else "."), cut)
    s = spike.sum() * monthly
    if s > 20:
        add("Fix recurring consumption spikes", f"Investigate the {int((spike > 0).sum())} high-usage hours in the alert list.", s * 0.6)
    leak = (df.water_usage - df.expected_water).clip(lower=0).where(df.anomaly & (df.z_water > ANOMALY_Z), 0)
    if leak.sum() > 0:
        add("Inspect water lines for leaks", f"{int((leak > 0).sum())} hours of abnormal water use. Check valves, tanks and restrooms.", water=leak.sum() * monthly)
    if hvac and hvac["status"] != "Stable":
        add("Service HVAC system", f"Energy per degree of cooling rose {hvac['change_pct']:.1f}% in 14 days. Check filters, coils and refrigerant.", priority="High")
    daily = df.groupby(df.timestamp.dt.hour).electricity_usage.mean()
    if daily.max() > daily.mean() * 1.25:
        add("Shift flexible loads off peak", f"Average load peaks at {daily.idxmax():02d}:00. Move pumping and charging to night hours.", priority="Low")
    return sorted(recs, key=lambda r: -r["saving"])

def run(fid):
    log = []
    df = db.readings(fid)
    if len(df) < 336:
        raise ValueError("Need at least 14 days (336 hourly readings) for this facility.")
    log.append(f"Observed {len(df)} meter and sensor readings")
    df = detect(df)
    idle, waste, spike = waste_analysis(df)
    hvac, schedule = hvac_analysis(df), lighting_schedule(df)
    log.append(f"Detected {int(df.anomaly.sum())} anomalous hours")
    fc = forecast(df)
    log.append(f"Forecast {fc['total_kwh']:.0f} kWh for the next 7 days")
    recs = recommendations(df, idle, waste, spike, hvac, schedule)
    log.append(f"Prepared {len(recs)} recommendations")
    alerts = alerts_for(df)
    db.replace_alerts(fid, "energy", alerts)
    log.append(f"Raised {len(alerts)} alerts in the database")

    end = df.timestamp.max()
    last = df[df.timestamp > end - timedelta(days=30)]
    kwh, avoid = last.electricity_usage.sum(), last.avoidable_kwh.sum()
    kpi = dict(total_kwh=kwh, water_l=last.water_usage.sum(), cost=kwh * TARIFF_PER_KWH,
               savings=avoid * TARIFF_PER_KWH, co2_t=kwh * CO2_KG_PER_KWH / 1000,
               co2_cut_pct=avoid / kwh * 100 if kwh else 0,
               efficiency=100 * (1 - avoid / kwh) if kwh else 100, anomalies=int(last.anomaly.sum()))
    dist = {n: float(last[c].sum()) for c, n in PARTS.items() if last[c].notna().any()}
    week = df[df.timestamp > end - timedelta(days=7)]
    trend = [[str(r.timestamp), round(r.electricity_usage, 1), round(r.expected_kwh, 1), bool(r.anomaly)]
             for r in week.itertuples()]
    by_day = last.groupby(last.timestamp.dt.date)[["electricity_usage", "water_usage"]].sum()
    heat = last.groupby([last.timestamp.dt.dayofweek, last.timestamp.dt.hour]).electricity_usage.mean()
    now = df.iloc[-1]
    return dict(
        kpi=kpi, distribution=dist, trend=trend,
        daily=[[str(d), round(r.electricity_usage), round(r.water_usage)] for d, r in by_day.iterrows()],
        heatmap=[[int(d), int(h), round(v, 1)] for (d, h), v in heat.items()],
        hvac=hvac, lighting=schedule, forecast=fc, recommendations=recs,
        alerts=sorted(alerts, key=lambda a: a["created_at"], reverse=True)[:25],
        evaluation=evaluate(df), log=log,
        live=dict(time=str(now.timestamp), kwh=float(now.electricity_usage), water=float(now.water_usage),
                  temp=None if pd.isna(now.outdoor_temp) else float(now.outdoor_temp),
                  occupancy=None if pd.isna(now.occupancy_count) else int(now.occupancy_count),
                  anomaly=bool(now.anomaly)))
