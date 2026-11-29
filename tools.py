"""Block 3: the four tools. The unit comes from the session, never from the model,
so the model has no way to read another tenant's record."""
import json
import re

import approvals
import config
import guardrails
import rag

TRADES = ["plumbing", "electrical", "hvac", "appliance", "general"]
URGENCIES = ["emergency", "urgent", "routine"]


def _spec(name, description, **params):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": params, "required": list(params)}}}


SPECS = [
    _spec("get_my_unit", "Appliances, repair history and open requests of the tenant's own unit."),
    _spec("search_rules", "Search the building rules: urgency, who pays, entry, building life.",
          query={"type": "string", "description": "Key words, e.g. 'leaking sink who pays'"}),
    _spec("check_openings", "Free technician times for one trade.",
          trade={"type": "string", "enum": TRADES}),
    _spec("request_work_order",
          "File a repair request for the manager to approve. Books nothing. "
          "Use only when the tenant wants a repair or a visit, with a slot id from check_openings.",
          trade={"type": "string", "enum": TRADES},
          problem={"type": "string", "description": "One sentence"},
          urgency={"type": "string", "enum": URGENCIES},
          slot_id={"type": "string", "description": "e.g. PL-1"}),
]


def _units():
    return json.loads((config.DATA_DIR / "units.json").read_text(encoding="utf-8"))


def _slots():
    return json.loads((config.DATA_DIR / "schedule.json").read_text(encoding="utf-8"))["slots"]


def get_my_unit(run):
    record = _units()[run.unit]
    mine = [{"id": o["id"], "status": o["status"], "problem": o["problem"], "slot_id": o["slot_id"]}
            for o in approvals.all_orders() if o["unit"] == run.unit]
    # name, phone, e-mail and balance are left out: the agent does not need them
    return json.dumps({"unit": run.unit, "appliances": record["appliances"],
                       "history": record["history"], "requests": mine})


def search_rules(run, query):
    hits = rag.search(run.llm, str(query))
    if not hits:
        return "No matching rule found."
    run.sources += [h["id"] for h in hits]
    return "\n\n".join(f"[{h['id']}] {h['text']}" for h in hits)


def _free_slots(trade):
    taken = approvals.booked_slots()
    return [s for s in _slots() if s["trade"] == trade and s["id"] not in taken]


def check_openings(run, trade):
    if trade not in TRADES:
        return f"ERROR: unknown trade '{trade}'. Use one of {TRADES}."
    free = _free_slots(trade)
    if not free:
        return f"No free {trade} times."
    run.offered += [s["id"] for s in free]
    return "\n".join(f"{s['id']}: {s['when']}" for s in free)


def request_work_order(run, trade, problem, urgency, slot_id):
    if trade not in TRADES or urgency not in URGENCIES:
        return f"ERROR: trade must be one of {TRADES} and urgency one of {URGENCIES}."
    if run.pending:
        return "ERROR: only one work order per request. It is already filed."
    if slot_id not in run.offered or slot_id not in [s["id"] for s in _free_slots(trade)]:
        return f"ERROR: {slot_id} is not a free {trade} time. Call check_openings first."
    if any(o["unit"] == run.unit and o["trade"] == trade and o["status"] == "pending"
           for o in approvals.all_orders()):
        return f"ERROR: this unit already has a pending {trade} request."
    # permission to enter is read from the tenant's own words by code; the model cannot grant it
    permission = bool(re.search(r"\b(you (may|can) (enter|come in|go in)|permission to enter is (yes|granted)|"
                                r"i give (you )?permission to enter)\b", run.request, re.I))
    order = approvals.create(run.unit, trade, guardrails.redact(str(problem))[0], urgency, slot_id, permission)
    run.pending.append(order["id"])
    return f"PENDING {order['id']}: waiting for the manager. Nothing is booked."


FUNCTIONS = {"get_my_unit": get_my_unit, "search_rules": search_rules,
             "check_openings": check_openings, "request_work_order": request_work_order}


def dispatch(run, name, args) -> str:
    """Run one tool. Every failure becomes an ERROR string that the model has to report."""
    if name not in FUNCTIONS:
        return f"ERROR: there is no tool called {name}."
    if name in run.down:
        run.broken.append(name)
        return f"ERROR: the {name} tool is not available right now."
    # keep only the arguments in the tool's spec: the small model likes to add extra ones (such as "unit")
    wanted = next(s["function"]["parameters"]["required"] for s in SPECS if s["function"]["name"] == name)
    missing = [key for key in wanted if key not in args]
    if missing:
        return f"ERROR: {name} needs the argument(s) {', '.join(missing)}."
    try:
        return FUNCTIONS[name](run, **{key: args[key] for key in wanted})
    except Exception as error:  # bad arguments, missing file, Ollama down ...
        run.broken.append(name)
        return f"ERROR: {name} failed ({type(error).__name__})."
