import json
import pandas as pd
import database as db
import graph
from config import OUTPUT_DIR
from data.seed import seed_database


def frame(rows, drop=()):
    return pd.DataFrame(rows).drop(columns=list(drop), errors="ignore")


def export(fid, name, state):
    folder = OUTPUT_DIR / f"facility_{fid}_{name.lower().replace(' ', '_')}"
    folder.mkdir(parents=True, exist_ok=True)
    overview = state["overview"]
    files = {"priority_actions": frame(overview["actions"]), "alert_feed": frame(overview["alerts"])}
    if state.get("energy"):
        files["energy_recommendations"] = frame(state["energy"]["recommendations"])
        files["energy_forecast_hourly"] = pd.DataFrame(state["energy"]["forecast"]["hourly"], columns=["timestamp", "forecast_kwh"])
    if state.get("maintenance"):
        files["maintenance_assets"] = frame(state["maintenance"]["assets"], ["trend"])
        files["maintenance_work_orders"] = frame(state["maintenance"]["work_orders"])
    if state.get("occupancy"):
        files["occupancy_zones"] = frame(state["occupancy"]["zones"])
        files["occupancy_forecast"] = pd.DataFrame(state["occupancy"]["forecast"], columns=["timestamp", "people"])
    if state.get("security"):
        files["security_incidents"] = frame(state["security"]["events"])
    for key, df in files.items():
        df.to_csv(folder / f"{key}.csv", index=False)
    summary = dict(health=overview["health"], scores=overview["scores"], engine=overview["engine"])
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    return folder, len(files) + 1


def main():
    if not db.facilities():
        seed_database()
    for f in db.facilities():
        state = graph.run(f["facility_id"])
        overview = state["overview"]
        folder, count = export(f["facility_id"], f["facility_name"], state)
        print(f"\n{f['facility_name']}  |  health {overview['health']}/100  |  {overview['engine']}")
        for a in overview["actions"][:5]:
            print(f"- [{a['priority']}] {a['agent']}: {a['action']}")
        print(f"{count} files saved in {folder.relative_to(OUTPUT_DIR.parent)}")


if __name__ == "__main__":
    main()
