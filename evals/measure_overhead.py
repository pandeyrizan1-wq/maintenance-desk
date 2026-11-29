"""How many input tokens are re-sent on every model call? (for the cost report)
  python -m evals.measure_overhead      -> reports/prompt_overhead.json
Counts come from Ollama's prompt_eval_count.
"""
import json

import ollama

import config
import tools


def count(system, specs):
    messages = [{"role": "system", "content": system}, {"role": "user", "content": "Hi"}]
    reply = ollama.chat(model=config.CHAT_MODEL, messages=messages, tools=specs or None,
                        options={"num_predict": 1, "num_ctx": config.NUM_CTX, "temperature": 0})
    return reply.prompt_eval_count


def main():
    soul = config.SOUL_FILE.read_text(encoding="utf-8")
    base = count("x", [])
    result = {"base_tokens": base,
              "soul_tokens": count(soul, []) - base,
              "tool_spec_tokens": count("x", tools.SPECS) - base}
    path = config.ROOT / "reports" / "prompt_overhead.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
