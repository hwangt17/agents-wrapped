"""Redaction for every snippet that leaves the reader.

Rules (docs/STATS.md): emails, API keys and tokens, long hex or base64
strings, URLs with queries, phone numbers, exact money amounts and home-directory
usernames in paths are removed. Snippets are at most 60 characters. Tool, skill, app and
model names stay: they may be shown (chat/CHAT.md, "What may be shown").
"""

import re

MAX_SNIPPET = 60

_WS = re.compile(r"\s+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL = re.compile(r"\b(?:https?|ftp)://[^\s<>\"')\]]+", re.I)
_KEY_PREFIX = re.compile(
    r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{8,}"
    r"|\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{10,}"
    r"|\bxox[abposr]-[A-Za-z0-9-]{8,}"
    r"|\bAKIA[0-9A-Z]{12,}"
    r"|\bAIza[0-9A-Za-z_-]{20,}"
    r"|\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]+)?"
    r"|\b(?:bearer|token|apikey|api_key|api-key|secret|password|passwd)\s*[:=]?\s*\S{6,}",
    re.I,
)
_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
_HEX = re.compile(r"\b[0-9a-f]{20,}\b", re.I)
_B64 = re.compile(r"[A-Za-z0-9+/_=-]{32,}")
_PHONE = re.compile(r"(?<![\w.])\+?\d[\d ().-]{7,}\d(?![\w.])")
# Exact money amounts ("$16,326", "₩3.4M", "50만원", "1,200 USD"). Money in general ("budget") stays.
# "$" needs two digits, a decimal or a suffix, so shell and regex positionals ("$1") stay; a bare "won" isn't money.
_MONEY = re.compile(
    r"\$\s?(?:\d{2,}[\d,]*|\d[.,]\d+|\d\s?(?:k|m|bn)\b)(?:\.\d+)?(?:\s?(?:k|m|bn|b)\b)?"
    r"|[€£¥₩]\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:k|m|bn|b)\b)?"
    r"|(?<![\d.,])\d[\d,]*(?:\.\d+)?\s?(?:천만\s?원|만\s?원|억\s?원|천\s?원|천만|만|억|원)"
    r"|(?<![\w.,])\d[\d,]*(?:\.\d+)?\s?(?:k|m|bn|thousand|million|billion)?\s?(?:usd|eur|gbp|krw|jpy|dollars?|bucks|euros?)\b",
    re.I)
_HOME_PATH = re.compile(
    r"(?:/Users/|/home/|[A-Za-z]:\\+Users\\+)[^/\\\s]+", re.I)


def _url_sub(m):
    url = m.group(0)
    if "?" in url or "#" in url:
        base = url.split("?", 1)[0].split("#", 1)[0]
        return base + "?[…]"
    return url


def _b64_sub(m):
    s = m.group(0)
    # Only long runs that mix letters and digits look like secrets.
    if re.search(r"\d", s) and re.search(r"[A-Za-z]", s):
        return "[token]"
    return s


def _phone_sub(m):
    s = m.group(0)
    digits = re.sub(r"\D", "", s)
    if 9 <= len(digits) <= 15:
        return "[phone]"
    return s


def clean(text, home_user=None):
    """Redact without truncating. Returns a single-line string."""
    if not text:
        return ""
    s = str(text)
    s = _HOME_PATH.sub("~", s)
    if home_user and len(home_user) >= 3:
        s = re.sub(r"(?<![A-Za-z0-9])" + re.escape(home_user) + r"(?![A-Za-z0-9])",
                   "[user]", s)
    s = _EMAIL.sub("[email]", s)
    s = _URL.sub(_url_sub, s)
    s = _KEY_PREFIX.sub("[key]", s)
    s = _UUID.sub("[id]", s)
    s = _HEX.sub("[hex]", s)
    s = _B64.sub(_b64_sub, s)
    s = _MONEY.sub("[amount]", s)
    s = _PHONE.sub(_phone_sub, s)
    s = _WS.sub(" ", s).strip()
    return s


def snippet(text, home_user=None, limit=MAX_SNIPPET):
    """Redact and cut to at most ``limit`` characters."""
    s = clean(text, home_user)
    if len(s) > limit:
        cut = s[: limit - 1]
        sp = cut.rfind(" ")
        if sp >= limit * 0.6:
            cut = cut[:sp]
        s = cut.rstrip(" ,.;:-") + "…"
    return s
