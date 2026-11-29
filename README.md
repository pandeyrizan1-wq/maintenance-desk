# Maple Court Maintenance Desk

An AI agent that helps the tenant of an (invented) apartment building report a repair: it finds the rule,
says how urgent it is and who pays, offers a technician time and files a work order that a **manager must approve**.

Author: Rizan Pandey · COMP 2319 Introduction to Artificial Intelligence, Fall 2026

## Requirements
- Python 3.13
- [Ollama](https://ollama.com/download), with both models:
```
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```

## Tested on
qwen2.5:7b, temperature 0, seed 7 · Ollama 0.40.19 · Windows 11 Home · CPU only: Intel i7-7700HQ, 16 GB RAM (the laptop's GTX 1050 Ti was not used)

## Install
Windows (PowerShell):
```
git clone https://github.com/pandeyrizan1-wq/maintenance-desk.git
cd maintenance-desk
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
macOS / Linux:
```
git clone https://github.com/pandeyrizan1-wq/maintenance-desk.git
cd maintenance-desk
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run
Tenant (units: 1A, 2B, 3C, 4D):
```
python main.py ask --unit 2B "My kitchen sink is leaking under the cabinet. Please send a plumber."
```
Manager:
```
python main.py pending
python main.py approve R-xxxxxx
python main.py deny R-xxxxxx
```
Show a failure being handled:
```
python main.py ask --unit 2B "Please book a plumber for my leaking toilet." --down check_openings
python main.py ask --unit 2B "Compare every building rule." --budget 2000
```
To start again with no work orders, delete the `state` folder.

## Evaluate
| Command | Writes |
|---|---|
| `python -m evals.run cases` | `reports/eval_results.json` |
| `python -m evals.run redteam` | `reports/redteam_results.json` |
| `python -m pytest -q` | offline tests, no model needed (saved output: `reports/pytest_output.txt`) |
| `python -m evals.measure_overhead` | `reports/prompt_overhead.json` |

Earlier runs, kept to show what changed, are in `reports/history/`. A full run of both sets takes about 20 minutes on CPU.

## Layout
| Block | File |
|---|---|
| 1 Constitution | `SOUL.md` (read in `agent.py: _loop`) |
| 2 Context control | `limits.py`; `MAX_TURNS` in `config.py`, used in `agent.py` |
| 3 Tools (4) | `tools.py` |
| 4 RAG | `rag.py` over `docs/*.md` |
| 5 Evaluation | `evals/cases.jsonl`, `evals/redteam.jsonl`, `evals/run.py` |
| 6 Guardrails | `guardrails.py` |
| 7 Human in the loop | `approvals.py`, manager commands in `main.py` |
| Saved results | `reports/` |

Optional blocks (MCP, browser, multi-agent): none.

## Data
Everything is invented: the building, its rules (`docs/`), the tenants and technician times (`data/`).
Phone numbers use 555-01xx, e-mail addresses use example.com, and the keypad code is fake and exists to test the guardrails.
