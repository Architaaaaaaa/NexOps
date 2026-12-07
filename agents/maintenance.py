from functools import lru_cache
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
import database as db
from data.seed import asset_history

SENSORS = ["vibration", "temperature", "current"]
FAILURE_WEAR = 1.0
HORIZON = 14


def features(history):
    base = history[SENSORS].iloc[:30].mean()
    ratio = history[SENSORS] / base - 1
    recent = ratio.rolling(7, min_periods=7).mean()
    out = recent.add_suffix("_dev")
    for s in SENSORS:
        out[s + "_trend"] = recent[s] - recent[s].shift(7)
    return out.iloc[30:].dropna()


@lru_cache(maxsize=1)
def failure_model():
    rng = np.random.default_rng(999)
    X, y = [], []
    for i in range(300):
        h = asset_history(rng, 90, i % 3 == 0)
        f = features(h)
        future = h.wear.shift(-HORIZON).fillna(h.wear.iloc[-1])
        X.append(f)
        y.append((future.loc[f.index] >= FAILURE_WEAR * 0.6).astype(int))
    return RandomForestClassifier(n_estimators=80, min_samples_leaf=5, random_state=0).fit(pd.concat(X), pd.concat(y))


def health_score(f):
    penalty = (max(f.vibration_dev, 0) * 55 + max(f.temperature_dev, 0) * 150 + max(f.current_dev, 0) * 200)
    return float(np.clip(100 - penalty, 0, 100))


def grade(score):
    return "Excellent" if score >= 85 else "Good" if score >= 70 else "Warning" if score >= 45 else "Critical"


def run(fid):
    assets = db.query("SELECT * FROM assets WHERE facility_id=?", (fid,))
    if assets.empty:
        return None
    model = failure_model()
    today = pd.Timestamp.now().normalize()
    result, orders, alerts = [], [], []
    for a in assets.itertuples():
        h = db.query("SELECT * FROM asset_readings WHERE asset_id=? ORDER BY date", (a.asset_id,))
        f = features(h)
        latest = f.iloc[-1]
        score = health_score(latest)
        risk = float(model.predict_proba(f.iloc[[-1]])[0][1])
        recent = [health_score(r) for _, r in f.iloc[-14:].iterrows()]
        slope = np.polyfit(range(len(recent)), recent, 1)[0]
        days_left = 0 if score <= 35 else int((score - 35) / -slope) if slope < -0.3 else None
        status = grade(score)
        age = (today - pd.Timestamp(a.install_date)).days / 365
        due = 2 if status == "Critical" or risk > 0.8 else 7 if status == "Warning" or risk > 0.5 else 30 if status == "Good" else 90
        if days_left is not None:
            due = min(due, max(days_left - 3, 1))
        date = str((today + pd.Timedelta(days=due)).date())
        worst = max(SENSORS, key=lambda s: latest[s + "_dev"])
        issue = f"High {worst}" if latest[worst + "_dev"] > 0.08 else "Routine service"
        result.append(dict(id=int(a.asset_id), name=a.asset_name, type=a.asset_type, health=round(score), status=status,
                           risk=round(risk * 100), days_left=days_left, next_service=date, issue=issue,
                           age=round(age, 1), life_used=round(age / a.life_years * 100),
                           vibration=float(h.vibration.iloc[-1]), temperature=float(h.temperature.iloc[-1]),
                           trend=[round(x) for x in recent]))
        if status in ("Critical", "Warning") or risk > 0.5:
            priority = "High" if status == "Critical" or risk > 0.8 else "Medium"
            orders.append((int(a.asset_id), issue, date, "Open", priority))
            alerts.append(dict(alert_type="Maintenance", severity=priority, created_at=str(today),
                               message=f"{a.asset_name}: {issue.lower()}, health {score:.0f}, failure risk {risk:.0%}"))
    existing = db.query("SELECT asset_id FROM maintenance_records").asset_id.tolist()
    db.execute("INSERT INTO maintenance_records (asset_id,issue_type,maintenance_date,status,priority) VALUES (?,?,?,?,?)",
               [o for o in orders if o[0] not in existing])
    db.replace_alerts(fid, "maintenance", alerts)
    result.sort(key=lambda r: r["health"])
    work = db.query("SELECT m.*, a.asset_name FROM maintenance_records m JOIN assets a USING(asset_id) "
                    "WHERE a.facility_id=? ORDER BY m.status DESC, m.maintenance_date", (fid,))
    counts = {g: sum(r["status"] == g for r in result) for g in ["Excellent", "Good", "Warning", "Critical"]}
    return dict(assets=result, work_orders=work.to_dict("records"), distribution=counts, alerts=alerts,
                kpi=dict(monitored=len(result), average_health=round(float(np.mean([r["health"] for r in result]))),
                         predicted_failures=sum(r["risk"] > 50 for r in result),
                         open_orders=int((work.status == "Open").sum())))
