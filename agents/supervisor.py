RANK = {"High": 0, "Medium": 1, "Low": 2}


def run(state):
    energy, maintenance = state.get("energy"), state.get("maintenance")
    occupancy, security = state.get("occupancy"), state.get("security")
    scores, actions, feed = {}, [], []
    if energy:
        scores["Energy"] = round(energy["kpi"]["efficiency"])
        actions += [dict(agent="Energy", priority=r["priority"], action=r["title"]) for r in energy["recommendations"][:3]]
    if maintenance:
        scores["Maintenance"] = maintenance["kpi"]["average_health"]
        actions += [dict(agent="Maintenance", priority=o["priority"], action=f"{o['asset_name']}: {o['issue_type']} by {o['maintenance_date']}")
                    for o in maintenance["work_orders"][:4]]
    if occupancy:
        scores["Occupancy"] = max(100 - occupancy["kpi"]["overcrowding"] // 2, 0)
        actions += [dict(agent="Occupancy", priority="Medium", action=a) for a in occupancy["advice"][:2]]
    if security:
        scores["Security"] = max(100 - security["kpi"]["last_week"] * 4, 0)
        actions += [dict(agent="Security", priority=e["severity"], action=f"Investigate {e['event_type']} at {e['zone']}")
                    for e in security["events"][:3]]
    if energy and occupancy and occupancy["kpi"]["people_now"] < 0.1 * sum(z["capacity"] for z in occupancy["zones"]):
        actions.append(dict(agent="Energy + Occupancy", priority="Medium", action="Building is nearly empty now: switch HVAC and lighting to setback"))
    for label, part in [("Energy", energy), ("Maintenance", maintenance), ("Occupancy", occupancy), ("Security", security)]:
        if part:
            feed += [dict(agent=label, severity=a["severity"], time=a["created_at"], message=a["message"]) for a in part["alerts"]]
    feed.sort(key=lambda a: a["time"], reverse=True)
    feed.sort(key=lambda a: RANK.get(a["severity"], 3))
    counts = {k: sum(a["severity"] == k for a in feed) for k in RANK}
    actions.sort(key=lambda a: RANK[a["priority"]])
    health = round(sum(scores.values()) / len(scores)) if scores else 0
    return dict(health=health, scores=scores, actions=actions, alerts=feed[:40], alert_counts=counts)
