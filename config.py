from pathlib import Path

BASE = Path(__file__).parent
DB_PATH = BASE / "data" / "facilityops.db"

TARIFF_PER_KWH = 9.0
WATER_COST_PER_L = 0.08
CO2_KG_PER_KWH = 0.71

ANOMALY_Z = 3.5
UNOCCUPIED_RATIO = 0.10
OUTPUT_DIR = BASE / "outputs"
