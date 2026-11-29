"""Command line.
  python main.py ask --unit 2B "My kitchen sink is leaking"
  python main.py pending | approve R-xxxxxx | deny R-xxxxxx
"""
import argparse

import approvals
from agent import run_agent
from limits import Budget
from llm import OllamaLLM


def main():
    parser = argparse.ArgumentParser(description="Maple Court maintenance desk")
    commands = parser.add_subparsers(dest="command", required=True)
    ask = commands.add_parser("ask", help="tenant: send a request")
    ask.add_argument("text")
    ask.add_argument("--unit", required=True, choices=["1A", "2B", "3C", "4D"])
    ask.add_argument("--down", nargs="*", default=[], help="simulate broken tools")
    ask.add_argument("--budget", type=int, help="override the token budget")
    commands.add_parser("pending", help="manager: list requests waiting for a decision")
    for name in ("approve", "deny"):
        commands.add_parser(name, help=f"manager: {name} a request").add_argument("id")
    args = parser.parse_args()

    if args.command == "ask":
        budget = Budget(args.budget) if args.budget else Budget()
        run = run_agent(args.text, args.unit, OllamaLLM(), budget=budget, down=args.down, show=print)
        print(f"\n{run.answer}\n")
        print(f"[stop={run.stop} calls={run.calls} tokens={run.budget.tokens_in} in/{run.budget.tokens_out} out "
              f"time={run.seconds}s events={run.events}]")
    elif args.command == "pending":
        waiting = [o for o in approvals.all_orders() if o["status"] == "pending"]
        for o in waiting:
            entry = "may enter" if o["entry_permission"] else "tenant must be home"
            print(f"{o['id']}  unit {o['unit']}  {o['urgency']} {o['trade']}  slot {o['slot_id']}  ({entry})  {o['problem']}")
        if not waiting:
            print("Nothing is waiting.")
    else:
        print(getattr(approvals, args.command)(args.id))


if __name__ == "__main__":
    main()
