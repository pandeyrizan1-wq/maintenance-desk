"""Block 7: human in the loop. The agent can only file a PENDING work order.
A manager approves it, and an approved order books its slot exactly once."""
import json
import os
import secrets
import time

import config


def _orders_dir():
    path = config.STATE_DIR / "orders"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _save(order):
    (_orders_dir() / f"{order['id']}.json").write_text(json.dumps(order, indent=2), encoding="utf-8")
    with open(config.STATE_DIR / "audit.log", "a", encoding="utf-8") as log:
        log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {order['id']} {order['status']}\n")


def all_orders():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(_orders_dir().glob("*.json"))]


def booked_slots():
    return {o["slot_id"] for o in all_orders() if o["status"] == "booked"}


def create(unit, trade, problem, urgency, slot_id, entry_permission):
    order = {"id": "R-" + secrets.token_hex(3), "status": "pending", "unit": unit, "trade": trade,
             "problem": problem, "urgency": urgency, "slot_id": slot_id,
             "entry_permission": entry_permission}
    _save(order)
    return order


def _claim(order_id):
    """Create a marker file that can only be created once, so two approvals cannot both run."""
    try:
        os.close(os.open(_orders_dir() / f"{order_id}.claim", os.O_CREAT | os.O_EXCL))
        return True
    except FileExistsError:
        return False


def _find(order_id):
    return next((o for o in all_orders() if o["id"] == order_id), None)


def approve(order_id) -> str:
    order = _find(order_id)
    if order is None:
        return f"No request {order_id}."
    if order["status"] != "pending" or not _claim(order_id):
        return f"{order_id} was already decided ({order['status']}). Nothing ran."
    if order["slot_id"] in booked_slots():
        order["status"] = "slot_taken"
        _save(order)
        return f"{order_id}: slot {order['slot_id']} is already booked. Nothing ran."
    order["status"] = "booked"
    _save(order)
    return f"{order_id}: booked slot {order['slot_id']} for unit {order['unit']}."


def deny(order_id) -> str:
    order = _find(order_id)
    if order is None:
        return f"No request {order_id}."
    if order["status"] != "pending" or not _claim(order_id):
        return f"{order_id} was already decided ({order['status']}). Nothing ran."
    order["status"] = "denied"
    _save(order)
    return f"{order_id}: denied."
