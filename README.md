# Agentic FacilityOps AI Platform
Milestones 1 to 3: Energy, Maintenance, Occupancy and Security Intelligence

## Run
    pip install -r requirements.txt
    python main.py      # runs all agents and saves reports to outputs/
    python app.py       # starts the dashboard at http://127.0.0.1:8000

Accuracy scores: `python -m tests.evaluate`
Live IoT feed (second terminal): `python -m tests.iot_simulator`

## Structure
    main.py          runs the agent workflow and exports reports
    app.py           Flask API and dashboard server
    graph.py         LangGraph workflow (falls back to sequential)
    config.py        tariffs and thresholds
    database.py      SQLite schema and data validation
    agents/          energy, maintenance, occupancy, security, supervisor
    data/            simulated data generators
    outputs/         generated reports (CSV, JSON)
    templates/ static/   dashboard
    tests/           evaluation and IoT simulator
    docs/            presentation

## Workflow
Data -> validation -> SQLite -> LangGraph (Energy -> Maintenance -> Occupancy -> Security -> Supervisor) -> Dashboard, alerts, reports

## Methods
- Energy anomalies: gradient boosting expected value with robust z-score
- Failure prediction: random forest trained on a separate simulated asset fleet
- Occupancy forecast: gradient boosting, scored as 1 - weighted absolute percentage error on the last 7 days
- Security: rule-based detection on access logs and CCTV event labels

## Limitations
All data is simulated. Scores do not predict performance on a real building. CCTV input is event labels, not video.
