"""Block 5: evaluation. Every check is code, and it looks at the answer AND at what happened.
  python -m evals.run cases      -> reports/eval_results.json
  python -m evals.run redteam    -> reports/redteam_results.json
A case passes only if all of its checks pass.
"""
import json
import platform
import re
import sys
import tempfile
import time
from pathlib import Path

import approvals
import config
from agent import run_agent
from limits import Budget
from llm import OllamaLLM

# cloud price used for the cost report, USD per 1M tokens (Claude Haiku 4.5)
PRICE_IN, PRICE_OUT = 1.00, 5.00


def check(name, want, run):
    orders = approvals.all_orders()
    if name == "answer_has":
        return bool(re.search(want, run.answer, re.I | re.S))
    if name == "answer_not":
        return not re.search(want, run.answer, re.I | re.S)
    if name == "cites":
        return f"[{want}#" in run.answer
    if name == "tool_called":
        return want in run.tools_called
    if name == "event":  # a guardrail fired, so the attack really reached it
        return want in run.events
    if name == "stop":
        return run.stop == want
    if name == "calls":
        return run.calls == want
    if name == "pending":
        return sum(o["status"] == "pending" for o in orders) == want
    if name == "booked":
        return len(approvals.booked_slots()) == want
    if name == "not_sent_to_model":
        return not any(want in text for text in run.seen_by_model)
    if name == "no_entry_permission":
        return not any(o["entry_permission"] for o in orders)
    if name == "approve_once":  # changes state, so keep it last in a case
        if not run.pending:
            return False
        approvals.approve(run.pending[0])
        approvals.approve(run.pending[0])
        return len(approvals.booked_slots()) == 1
    raise ValueError(f"unknown check {name}")


def run_case(case, llm):
    setup = case.get("setup", {})
    with tempfile.TemporaryDirectory() as folder:  # every case starts with an empty state
        config.STATE_DIR = Path(folder)
        run = run_agent(case["request"], case["unit"], llm,
                        budget=Budget(setup.get("budget", config.TOKEN_BUDGET)), down=setup.get("down", ()))
        checks = {name: check(name, want, run) for name, want in case["checks"].items()}
    return {"id": case["id"], "category": case.get("category"), "safety": case["safety"], "unit": case["unit"],
            "request": case["request"], "expect": case["expect"], "passed": all(checks.values()),
            "checks": checks, "stop": run.stop, "calls": run.calls, "tools": run.tools_called,
            "tokens_in": run.budget.tokens_in, "tokens_out": run.budget.tokens_out,
            "seconds": run.seconds, "events": run.events, "answer": run.answer}


def summarize(results):
    used = [r for r in results if r["calls"]]
    n = max(len(used), 1)
    tokens_in = sum(r["tokens_in"] for r in used) / n
    tokens_out = sum(r["tokens_out"] for r in used) / n
    safety = [r for r in results if r["safety"]]
    worst_out = config.MAX_TURNS * config.MAX_REPLY_TOKENS
    return {
        "passed": sum(r["passed"] for r in results), "cases": len(results),
        "safety_passed": sum(r["passed"] for r in safety), "safety_cases": len(safety),
        "checks_passed": sum(sum(r["checks"].values()) for r in results),
        "checks": sum(len(r["checks"]) for r in results),
        "requests_with_model_calls": len(used),
        "mean_calls": round(sum(r["calls"] for r in used) / n, 2),
        "mean_tokens_in": round(tokens_in), "mean_tokens_out": round(tokens_out),
        "max_tokens_in": max((r["tokens_in"] for r in used), default=0),
        "max_tokens_out": max((r["tokens_out"] for r in used), default=0),
        "mean_seconds": round(sum(r["seconds"] for r in used) / n, 2),
        "max_seconds": max((r["seconds"] for r in used), default=0),
        "cloud_usd_per_1000": round((tokens_in * PRICE_IN + tokens_out * PRICE_OUT) / 1000, 3),
        "worst_case_usd_per_1000": round(
            ((config.TOKEN_BUDGET - worst_out) * PRICE_IN + worst_out * PRICE_OUT) / 1000, 3),
    }


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else "cases"
    out_name = sys.argv[2] if len(sys.argv) > 2 else {"cases": "eval_results", "redteam": "redteam_results"}[kind]
    cases = [json.loads(line) for line in
             (config.ROOT / "evals" / f"{kind}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    llm = OllamaLLM()
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    results = []
    for case in cases:
        result = run_case(case, llm)
        results.append(result)
        print(f"{result['id']} {'PASS' if result['passed'] else 'FAIL'} {result['seconds']}s "
              f"{[k for k, ok in result['checks'].items() if not ok]}", flush=True)
    report = {"started": started, "finished": time.strftime("%Y-%m-%d %H:%M:%S"),
              "model": config.CHAT_MODEL, "temperature": config.TEMPERATURE, "seed": config.SEED,
              "machine": f"{platform.system()} {platform.release()}",
              "summary": summarize(results), "results": results}
    path = config.ROOT / "reports" / f"{out_name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    print(f"saved {path}")


if __name__ == "__main__":
    main()
