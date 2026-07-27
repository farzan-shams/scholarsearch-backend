import re

_SAFE_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")

def build_search_tsquery(raw_query: str) -> str | None:

    if not raw_query:
        return None
    
    tokens = _SAFE_TOKEN_RE.findall(raw_query)
    if not tokens:
        return None
    
    return " | ".join(tokens)