import pandas as pd
from agents import energy, occupancy, security, maintenance
import database as db
from data.energy_data import generate
from data.seed import seed_database


def energy_scores(seed):
    df = generate(seed=seed)
    return energy.evaluate(pd.concat([energy.detect(g.reset_index(drop=True)) for _, g in df.groupby("facility_id")]))


if __name__ == "__main__":
    if not db.facilities():
        seed_database()
    r = energy_scores(42)
    print(f"Energy anomaly detection : accuracy {r['accuracy']:.1%}, precision {r['precision']:.1%}, recall {r['recall']:.1%}")
    for f in db.facilities()[:3]:
        fid = f["facility_id"]
        o, m, s = occupancy.run(fid), maintenance.run(fid), security.run(fid)
        print(f"{f['facility_name']}: occupancy forecast accuracy {o['kpi']['forecast_accuracy']}%, "
              f"predicted failures {m['kpi']['predicted_failures']}, security incidents {s['kpi']['incidents']}")
