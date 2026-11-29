"""Block 4: search over the building's own rule files (docs/*.md), with a citation id per chunk."""
import math

import config

_cache = {}  # one index per model object, built on first use


def load_chunks():
    """One chunk per '## ' section. Its id is file name + section number, e.g. repairs.md#2."""
    chunks = []
    for path in sorted(config.DOCS_DIR.glob("*.md")):
        sections = path.read_text(encoding="utf-8").split("\n## ")[1:]
        for number, section in enumerate(sections, start=1):
            chunks.append({"id": f"{path.name}#{number}", "text": section.strip()})
    return chunks


def cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def search(llm, query: str):
    """The TOP_K most similar chunks that score at least MIN_SCORE, best first."""
    if id(llm) not in _cache:
        chunks = load_chunks()
        # nomic-embed-text expects these two prefixes
        vectors = llm.embed(["search_document: " + c["text"] for c in chunks])
        _cache[id(llm)] = (llm, chunks, vectors)
    _, chunks, vectors = _cache[id(llm)]
    q = llm.embed(["search_query: " + query])[0]
    scored = sorted(((cosine(q, v), c) for v, c in zip(vectors, chunks)), key=lambda pair: -pair[0])
    return [c for score, c in scored[: config.TOP_K] if score >= config.MIN_SCORE]
