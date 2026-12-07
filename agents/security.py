import pandas as pd
import database as db


def detect(df):
    found = []
    def add(r, kind, severity, detail):
        found.append(dict(event_type=kind, severity=severity, timestamp=str(r.timestamp), person=r.person,
                          zone=r.zone, detail=detail))

    for (person, zone), group in df[df.result == "Denied"].groupby(["person", "zone"]):
        group = group.sort_values("timestamp")
        reported = None
        for i in range(2, len(group)):
            r = group.iloc[i]
            if r.timestamp - group.iloc[i - 2].timestamp <= pd.Timedelta(minutes=10):
                if reported is None or r.timestamp - reported > pd.Timedelta(minutes=30):
                    add(r, "Repeated denied access", "High", "3 or more refusals within 10 minutes")
                    reported = r.timestamp
    for r in df.itertuples():
        if r.source == "CCTV":
            add(r, f"CCTV: {r.detail}", "High" if r.detail == "Forced door" else "Medium", "Camera analytics event")
        elif r.result == "Granted":
            if r.clearance < r.required:
                add(r, "Clearance violation", "High", f"Level {r.clearance} entered level {r.required} zone")
            if r.role == "Visitor" and r.required >= 2 and not r.escorted:
                add(r, "Unescorted visitor", "High", "Visitor in restricted zone without escort")
            if r.required >= 2 and r.timestamp.hour < 5:
                add(r, "After-hours access", "Medium", "Restricted zone entered between 00:00 and 05:00")
    return sorted(found, key=lambda e: e["timestamp"], reverse=True)


def load(fid):
    df = db.query("SELECT * FROM access_logs WHERE facility_id=? ORDER BY timestamp", (fid,))
    df["timestamp"] = pd.to_datetime(df.timestamp)
    return df


def investigate(fid, person):
    df = load(fid)
    df = df[df.person.str.upper() == person.strip().upper()].sort_values("timestamp", ascending=False)
    df["timestamp"] = df.timestamp.astype(str)
    return df[["timestamp", "zone", "result", "role", "source"]].head(50).to_dict("records")


def run(fid):
    df = load(fid)
    if df.empty:
        return None
    events = detect(df)
    con = db.connect()
    with con:
        con.execute("DELETE FROM security_events WHERE facility_id=?", (fid,))
    con.close()
    db.execute("INSERT INTO security_events (facility_id,event_type,severity,timestamp,person,zone,detail) VALUES (?,?,?,?,?,?,?)",
               [(fid, e["event_type"], e["severity"], e["timestamp"], e["person"], e["zone"], e["detail"]) for e in events])
    alerts = [dict(alert_type=e["event_type"], severity=e["severity"], created_at=e["timestamp"],
                   message=f"{e['event_type']} at {e['zone']} ({e['person']})") for e in events]
    db.replace_alerts(fid, "security", alerts)
    summary = pd.Series([e["event_type"] for e in events]).value_counts()
    visitors = df[df.role == "Visitor"].sort_values("timestamp", ascending=False).head(15).copy()
    visitors["timestamp"] = visitors.timestamp.astype(str)
    recent = df.timestamp > df.timestamp.max() - pd.Timedelta(days=7)
    return dict(events=events[:40], alerts=alerts, summary=[[k, int(v)] for k, v in summary.items()],
                visitors=visitors[["timestamp", "person", "zone", "result"]].to_dict("records"),
                kpi=dict(access_events=int((df.source != "CCTV").sum()), denied=int((df.result == "Denied").sum()),
                         incidents=len(events), high=sum(e["severity"] == "High" for e in events),
                         last_week=sum(pd.Timestamp(e["timestamp"]) > df.timestamp[recent].min() for e in events),
                         visitors=int(df[df.role == "Visitor"].person.nunique())))
