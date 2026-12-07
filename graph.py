import time
from typing import TypedDict
from agents import energy, maintenance, occupancy, security, supervisor


class State(TypedDict, total=False):
    facility_id: int
    energy: dict
    maintenance: dict
    occupancy: dict
    security: dict
    overview: dict
    log: list


def energy_node(state):
    try:
        return {"energy": energy.run(state["facility_id"])}
    except ValueError:
        return {"energy": None}


def maintenance_node(state):
    return {"maintenance": maintenance.run(state["facility_id"])}


def occupancy_node(state):
    return {"occupancy": occupancy.run(state["facility_id"])}


def security_node(state):
    return {"security": security.run(state["facility_id"])}


def supervisor_node(state):
    return {"overview": supervisor.run(state)}


def timed(label, node):
    def run_node(state):
        start = time.perf_counter()
        update = node(state)
        update["log"] = state.get("log", []) + [dict(agent=label, seconds=round(time.perf_counter() - start, 2))]
        return update
    return run_node


NODES = [("energy_agent", "Energy", energy_node), ("maintenance_agent", "Maintenance", maintenance_node),
         ("occupancy_agent", "Occupancy", occupancy_node), ("security_agent", "Security", security_node),
         ("supervisor_agent", "Supervisor", supervisor_node)]


def build_graph():
    from langgraph.graph import StateGraph, START, END
    graph = StateGraph(State)
    previous = START
    for name, label, node in NODES:
        graph.add_node(name, timed(label, node))
        graph.add_edge(previous, name)
        previous = name
    graph.add_edge(previous, END)
    return graph.compile()


def run(facility_id):
    state = {"facility_id": facility_id}
    try:
        app = build_graph()
    except ImportError:
        for _, label, node in NODES:
            state.update(timed(label, node)(state))
        engine = "Sequential (LangGraph not installed)"
    else:
        state = app.invoke(state)
        engine = "LangGraph"
    state["overview"]["engine"] = engine
    state["overview"]["log"] = state.get("log", [])
    return state
