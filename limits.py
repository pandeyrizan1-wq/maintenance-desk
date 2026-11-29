"""Block 2: context control (token budget, step limit lives in agent.py, long results are cut)."""
import json

import config


class BudgetExceeded(Exception):
    pass


def estimate_tokens(obj) -> int:
    """Rough and on the high side: about 3 characters per token."""
    return len(json.dumps(obj, ensure_ascii=False, default=str)) // 3 + 1


class Budget:
    def __init__(self, limit: int = config.TOKEN_BUDGET):
        self.limit = limit
        self.tokens_in = 0
        self.tokens_out = 0

    @property
    def used(self) -> int:
        return self.tokens_in + self.tokens_out

    def reserve(self, messages, specs) -> None:
        """Called BEFORE a model call. A call that could pass the limit is never sent."""
        need = estimate_tokens(messages) + estimate_tokens(specs) + config.MAX_REPLY_TOKENS
        if self.used + need > self.limit:
            raise BudgetExceeded(f"next call needs up to {need} tokens, {self.limit - self.used} left")

    def charge(self, tokens_in: int, tokens_out: int) -> None:
        """Called after a model call with the real counts from Ollama."""
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out


def clip(text: str) -> str:
    if len(text) <= config.MAX_TOOL_CHARS:
        return text
    return text[: config.MAX_TOOL_CHARS] + " ...[cut]"
