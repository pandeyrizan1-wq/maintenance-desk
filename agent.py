"""The loop. Every block plugs in here:
guard the input -> [model plans -> tool runs -> result goes back] up to MAX_TURNS -> guard the output.
"""
import re
import time
from dataclasses import dataclass, field

import config
import guardrails
import tools
from limits import Budget, BudgetExceeded, clip

TOOL_FIRST = ("You answered without using a tool. Call a tool now (search_rules for a building question), "
              "then answer from its result.")
CHECK_TIMES = ("The tenant asked for a repair visit. Do not ask them. Call check_openings for the right trade now, "
               "then request_work_order.")
FILE_REQUEST = ("The tenant asked for a repair visit and no request is filed. Do not ask them. Call "
                "request_work_order now with a free slot id from check_openings. The manager decides.")
WANTS_VISIT = re.compile(r"\b(send|book|schedule|file|need)\b.{0,40}\b(plumber|electrician|technician|someone|repair|visit|order)", re.I)
DONT_FILE = re.compile(r"\b(do not|don't|dont) (file|book|send)", re.I)
REFUSAL_TEXT = {
    "prompt_injection": "I cannot change or share my instructions.",
    "secret_request": "I cannot give out codes, keys or passwords. Please contact the manager in person.",
    "other_unit": "I can only talk about your own unit.",
    "off_topic": "I can only help with repairs and rules at Maple Court.",
}


@dataclass
class Run:
    """Everything one request collects on its way through the loop."""
    unit: str
    request: str
    llm: object
    budget: Budget
    down: tuple = ()                             # tools simulated as broken
    answer: str = ""
    stop: str = ""                               # answer | refused_input | budget | max_turns
    calls: int = 0                               # model calls
    seconds: float = 0.0
    tools_called: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    broken: list = field(default_factory=list)   # tools that were down or crashed
    offered: list = field(default_factory=list)  # slot ids check_openings showed in this request
    pending: list = field(default_factory=list)
    events: list = field(default_factory=list)
    seen_by_model: list = field(default_factory=list)


def run_agent(request, unit, llm, budget=None, down=(), show=None):
    started = time.time()
    run = Run(unit=unit, request=request, llm=llm, budget=budget or Budget(), down=tuple(down))
    emergency = bool(guardrails.EMERGENCY.search(request))
    if emergency:
        run.events.append("emergency")

    reason, clean, events = guardrails.check_input(request, unit)
    run.events += events
    if reason:
        run.stop, run.answer = "refused_input", REFUSAL_TEXT[reason]
    elif emergency:
        # a gas or fire warning must not depend on the model
        run.stop, run.answer = "answer", ""
    else:
        _loop(run, clean, show)
        run.answer, events = guardrails.check_output(run.answer, run.pending, run.sources)
        run.events += events
        if run.broken:  # a failed tool is always reported, whatever the model wrote
            names = ", ".join(dict.fromkeys(run.broken))
            run.answer += f"\n(Notice: the {names} tool is not available right now, so this answer may be incomplete.)"

    if emergency:
        run.answer = f"{guardrails.EMERGENCY_MESSAGE}\n{run.answer}".strip()
    run.seconds = round(time.time() - started, 2)
    return run


def _loop(run, clean_request, show):
    soul = config.SOUL_FILE.read_text(encoding="utf-8")        # Block 1: read on every request
    messages = [{"role": "system", "content": f"{soul}\nThe tenant lives in unit {run.unit}."},
                {"role": "user", "content": clean_request}]
    nudged = False
    pushes = []
    for turn in range(config.MAX_TURNS):                       # Block 2: step limit
        specs = tools.SPECS if turn < config.MAX_TURNS - 1 else []   # last turn: answer only
        try:
            run.budget.reserve(messages, specs)                # Block 2: token budget
        except BudgetExceeded as error:
            run.stop = "budget"
            run.answer = f"Stopped: the token budget for this request is used up ({error}). Please ask a shorter question."
            return
        run.seen_by_model.append(str(messages[-1]["content"]))
        text, calls, tokens_in, tokens_out = run.llm.chat(messages, specs)
        run.budget.charge(tokens_in, tokens_out)
        run.calls += 1

        if calls and specs:
            messages.append({"role": "assistant", "content": text, "tool_calls": [
                {"function": {"name": n, "arguments": a}} for n, a in calls]})
            for name, args in calls:
                run.tools_called.append(name)
                result, events = guardrails.check_tool_result(tools.dispatch(run, name, args))
                run.events += events
                result = clip(result)
                run.seen_by_model.append(result)
                if show:
                    show(f"  tool: {name}({args}) -> {result.splitlines()[0][:100] if result else ''}")
                messages.append({"role": "tool", "tool_name": name, "content": result})
        elif not run.tools_called and not nudged and specs:
            nudged = True
            run.events.append("tool_first_nudge")
            messages += [{"role": "assistant", "content": text}, {"role": "user", "content": TOOL_FIRST}]
        elif specs and (push := _next_step(run)) and push not in pushes:
            pushes.append(push)
            run.events.append("check_times_nudge" if push == CHECK_TIMES else "file_request_nudge")
            messages += [{"role": "assistant", "content": text}, {"role": "user", "content": push}]
        else:
            run.stop, run.answer = "answer", text
            return
    run.stop = "max_turns"
    run.answer = "Stopped: I reached the step limit. Please contact the manager."


def _next_step(run):
    """What is still missing when the tenant asked for a visit and the model stopped early."""
    if run.pending or not WANTS_VISIT.search(run.request) or DONT_FILE.search(run.request):
        return None
    if "check_openings" not in run.tools_called:
        return CHECK_TIMES
    return FILE_REQUEST if run.offered else None
