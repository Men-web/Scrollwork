"""纯原生模糊匹配与字数统计，规则与前端 composables/fuzzy.js 保持一致。"""
import re

_IMG_RE = re.compile(r'!\[[^\]]*\]\([^)]+\)')
_WS_RE = re.compile(r'\s+')


def tokenize(query: str | None) -> list[str]:
    return [t for t in str(query or '').strip().lower().split() if t]


def _token_positions(text_lower: str, token: str) -> list[int] | None:
    exact = text_lower.find(token)
    if exact >= 0:
        return list(range(exact, exact + len(token)))
    pos = []
    j = 0
    for i, ch in enumerate(text_lower):
        if j < len(token) and ch == token[j]:
            pos.append(i)
            j += 1
            if j == len(token):
                return pos
    return None


def fuzzy_match(text: str | None, query: str | None) -> bool:
    tokens = tokenize(query)
    if not tokens:
        return True
    lower = str(text or '').lower()
    return all(_token_positions(lower, t) is not None for t in tokens)


def char_count(text: str | None) -> int:
    return len(_WS_RE.sub('', _IMG_RE.sub('', str(text or ''))))
