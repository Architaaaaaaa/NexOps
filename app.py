import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request, Response
from agents import energy, security
import database as db
import graph
from data.energy_data import SITES, reading, inject
from data.seed import seed_database
from config import TARIFF_PER_KWH

app = Flask(__name__)
app.json.sort_keys = False
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
cache = {}
rng = np.random.default_rng()


def analyse(fid):
    if fid not in cache:
        cache[fid] = graph.run(fid)
    return cache[fid]


def error(message, code=400):
    return jsonify(error=message), code


@app.get("/")
def home():
    return render_template("index.html", tariff=TARIFF_PER_KWH)


@app.get("/api/facilities")
def facilities():
    return jsonify(db.facilities())


@app.get("/api/facility/<int:fid>")
def facility(fid):
    return jsonify(analyse(fid))


@app.get("/api/investigate/<int:fid>")
def investigate(fid):
    return jsonify(security.investigate(fid, request.args.get("person", "")))


@app.post("/api/workorder/<int:order>")
def close_order(order):
    db.execute("UPDATE maintenance_records SET status='Completed' WHERE maintenance_id=?", [(order,)])
    cache.clear()
    return jsonify(ok=True)


def ingest_frame(raw):
    df, rejected = db.validate(raw)
    if df.empty:
        raise ValueError("No valid rows found.")
    db.insert_readings(df)
    for fid in set(df.facility_id):
        cache.pop(int(fid), None)
    return jsonify(inserted=len(df), rejected=rejected)


@app.post("/api/upload")
def upload():
    f = request.files.get("file")
    if not f:
        return error("Choose a CSV file.")
    try:
        return ingest_frame(pd.read_csv(f).drop(columns="true_label", errors="ignore"))
    except Exception as e:
        return error(str(e))


@app.post("/api/ingest")
def ingest():
    body = request.get_json(silent=True)
    if not body:
        return error("Send JSON.")
    try:
        return ingest_frame(pd.DataFrame(body if isinstance(body, list) else [body]))
    except Exception as e:
        return error(str(e))


@app.post("/api/simulate/<int:fid>")
def simulate(fid):
    site = next((s for s in SITES if s[0] == fid), None)
    if not site:
        return error("Simulation works only for the three demo facilities.")
    row = reading(site, db.readings(fid).timestamp.max() + pd.Timedelta(hours=1), rng)
    if request.args.get("fault"):
        inject(row, str(rng.choice(["hvac", "lighting", "equipment", "water"])), rng)
    row["electricity_usage"] = sum(row[c] for c in energy.PARTS)
    return ingest_frame(pd.DataFrame([row]))


@app.post("/api/reset")
def reset():
    seed_database()
    cache.clear()
    return jsonify(ok=True)


@app.get("/api/report/<int:fid>")
def report(fid):
    actions = analyse(fid)["overview"]["actions"]
    return Response(pd.DataFrame(actions).to_csv(index=False), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=facility_report_{fid}.csv"})


if not db.facilities():
    seed_database()


if __name__ == "__main__":
    print("Open http://127.0.0.1:8000")
    app.run(port=8000, debug=False)
