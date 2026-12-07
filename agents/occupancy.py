import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
import database as db

CROWD_LEVEL = 0.9


def features(df, zones):
    t = pd.to_datetime(df.timestamp).dt
    return pd.DataFrame({"zone": df.zone.map(zones).values, "hour": t.hour.values, "dow": t.dayofweek.values,
                         "weekend": (t.dayofweek >= 5).astype(int).values})


def fit_predict(train, future, zones):
    model = HistGradientBoostingRegressor(loss="absolute_error", max_iter=150, random_state=0,
                                          categorical_features=[0])
    model.fit(features(train, zones), train.occupancy_count / train.capacity)
    return np.clip(model.predict(features(future, zones)), 0, 1.2) * future.capacity.values


def accuracy(actual, predicted):
    return float(max(0, 1 - np.abs(actual - predicted).sum() / max(actual.sum(), 1)) * 100)


def run(fid):
    df = db.query("SELECT * FROM occupancy_records WHERE facility_id=?", (fid,))
    if df.empty:
        return None
    df["timestamp"] = pd.to_datetime(df.timestamp)
    df["ratio"] = df.occupancy_count / df.capacity
    zones = {z: i for i, z in enumerate(sorted(df.zone.unique()))}
    end = df.timestamp.max()
    cut = end - pd.Timedelta(days=7)
    train, test = df[df.timestamp <= cut], df[df.timestamp > cut]
    score = accuracy(test.occupancy_count.values, fit_predict(train, test, zones))

    times = pd.date_range(end + pd.Timedelta(hours=1), periods=168, freq="h")
    capacity = df.groupby("zone").capacity.max()
    future = pd.DataFrame([(t, z, capacity[z]) for t in times for z in zones], columns=["timestamp", "zone", "capacity"])
    future["predicted"] = fit_predict(df, future, zones)
    total = future.groupby("timestamp").predicted.sum()

    month = df[df.timestamp > end - pd.Timedelta(days=30)]
    working = month[month.timestamp.dt.hour.between(9, 17) & (month.timestamp.dt.dayofweek < 5)]
    usage, advice = [], []
    for z in zones:
        w = working[working.zone == z]
        avg, peak = w.ratio.mean() * 100, w.ratio.quantile(0.95) * 100
        now = df[(df.zone == z) & (df.timestamp == end)].iloc[0]
        usage.append(dict(zone=z, capacity=int(capacity[z]), now=int(now.occupancy_count), average=round(avg), peak=round(peak)))
        if peak >= 85:
            advice.append(f"{z}: peak use {peak:.0f}%. Stagger timings or move overflow to under-used areas.")
        elif avg < 40:
            advice.append(f"{z}: average use only {avg:.0f}%. Consolidate or repurpose part of this space.")
    crowd = month[month.ratio >= CROWD_LEVEL].sort_values("timestamp", ascending=False)
    alerts = [dict(alert_type="Overcrowding", severity="High" if r.ratio >= 1 else "Medium", created_at=str(r.timestamp),
                   message=f"{r.zone} at {r.ratio:.0%} of capacity ({r.occupancy_count}/{r.capacity})")
              for r in crowd.head(25).itertuples()]
    db.replace_alerts(fid, "occupancy", alerts)
    heat = month.groupby(["zone", month.timestamp.dt.hour]).ratio.mean()
    latest = df[df.timestamp == end]
    return dict(zones=usage, alerts=alerts, advice=advice or ["Space use is balanced across zones."],
                heatmap=[[z, int(h), round(v * 100)] for (z, h), v in heat.items()],
                forecast=[[str(t), round(v)] for t, v in total.items()],
                kpi=dict(people_now=int(latest.occupancy_count.sum()),
                         occupancy_rate=round(float(working.occupancy_count.sum() / working.capacity.sum() * 100)),
                         overcrowding=len(crowd), forecast_accuracy=round(score, 1),
                         peak_forecast=round(float(total.max()))))
