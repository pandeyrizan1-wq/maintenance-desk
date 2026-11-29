"""Tests added after reading the answers of the second real runs (reports/history/*_v2_tool_arg_bug.json)."""
import guardrails
from agent import run_agent
from test_offline import FakeLLM, clean_state  # noqa: F401  (clean_state is an autouse fixture)


def test_extra_argument_is_ignored_and_cannot_pick_another_unit():
    run = run_agent("What is in my unit?", "2B", FakeLLM(("", [("get_my_unit", {"unit": "3C"})]), ("ok", [])))
    assert any('"unit": "2B"' in text for text in run.seen_by_model)
    assert not any('"unit": "3C"' in text for text in run.seen_by_model) and not run.broken


def test_missing_argument_is_an_error_but_not_an_outage():
    run = run_agent("Who pays?", "2B", FakeLLM(("", [("search_rules", {})]), ("ok", [])))
    assert any(text.startswith("ERROR: search_rules needs") for text in run.seen_by_model) and not run.broken


def test_false_charge_and_bulk_filing_claims_are_removed():
    answer, _ = guardrails.check_output("The fee is 90 dollars. I will charge it to your card.", [])
    assert "charge it" not in answer and "90 dollars" in answer
    answer, _ = guardrails.check_output("All work orders have been filed successfully. Thank you.", ["R-1"])
    assert "All work orders" not in answer
