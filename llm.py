"""The only file that talks to Ollama. Tests replace it with a fake."""
import ollama

import config


class OllamaLLM:
    def chat(self, messages, tools):
        """One model call. Returns (text, [(tool_name, args)], tokens_in, tokens_out)."""
        reply = ollama.chat(
            model=config.CHAT_MODEL,
            messages=messages,
            tools=tools or None,
            options={"temperature": config.TEMPERATURE, "seed": config.SEED,
                     "num_ctx": config.NUM_CTX, "num_predict": config.MAX_REPLY_TOKENS},
        )
        calls = [(c.function.name, dict(c.function.arguments or {})) for c in (reply.message.tool_calls or [])]
        return reply.message.content or "", calls, reply.prompt_eval_count or 0, reply.eval_count or 0

    def embed(self, texts):
        """Returns one vector per text."""
        return ollama.embed(model=config.EMBED_MODEL, input=texts).embeddings
