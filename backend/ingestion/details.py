"""
Salary and workplace as each job board writes them, in one form.

Only what the employer published is stored: no estimates, no conversion, and
nothing when the numbers do not make sense.
"""
import html
import re

_PERIODS = (("hour", r"hour|\bhr\b"), ("day", r"\bday|daily"), ("week", r"week"), ("month", r"month"), ("year", r"year|annual"))
_SYMBOLS = {"£": "GBP", "€": "EUR", "₹": "INR", "¥": "JPY", "₩": "KRW", "zł": "PLN", "₪": "ILS"}
# Below or above these a "yearly" figure is a typo or another period.
_SANE = {"year": (5000, 50_000_000), "month": (300, 5_000_000), "week": (50, 1_000_000), "day": (20, 500_000), "hour": (3, 50_000)}


def period(text):
    return next((name for name, rule in _PERIODS if re.search(rule, text or "", re.I)), None)


def salary(low, high, currency, every):
    """The four salary fields, or {} when the range is not usable."""
    try:
        low, high = round(float(low or high)), round(float(high or low))
    except (TypeError, ValueError):
        return {}
    if every not in _SANE or not currency or len(currency) != 3 or low > high:
        return {}
    least, most = _SANE[every]
    if not least <= low <= high <= most:
        return {}
    return {"salary_min": low, "salary_max": high, "salary_currency": currency.upper(), "salary_period": every}


def workplace(text):
    """remote, hybrid, onsite or None."""
    t = re.sub(r"[^a-zåäö]", "", (text or "").lower())
    if "hybrid" in t:
        return "hybrid"
    if "remote" in t or "distans" in t:
        return "remote"
    if "onsite" in t or "office" in t or "påplats" in t:
        return "onsite"
    return None


def number(text):
    """"$222,800", "€25.000" and "78 300,50" as numbers."""
    digits = re.sub(r"[^\d.,]", "", text or "")
    digits = re.sub(r"[.,](?=\d{3}(\D|$))", "", digits)
    digits = digits.replace(",", ".")
    try:
        return float(digits)
    except ValueError:
        return None


def greenhouse_salary(content):
    """
    The first pay range of a posting. Companies list one per country or zone.

    <div class="title">Annual Salary:</div><div class="pay-range"><span>$222,800
    </span><span class="divider">&mdash;</span><span>$290,000 USD</span></div>
    """
    text = html.unescape(content or "")
    match = re.search(r'(?:<div class="title">(.*?)</div>\s*)?<div class="pay-range">\s*<span>(.*?)</span>.*?<span>([^<]*)</span>\s*</div>',
                      text, re.S)
    if not match:
        return {}
    title, low, high = (html.unescape(re.sub(r"<[^>]+>", " ", part or "")) for part in match.groups())
    code = re.search(r"\b([A-Z]{3})\b", high)
    currency = code[1] if code else next((c for s, c in _SYMBOLS.items() if s in high), None)
    first, last = number(low), number(high)
    # The title seldom says "monthly"; the size of the number does.
    every = period(title) or ("hour" if last and last < 500 else "year")
    return salary(first, last, currency, every)


def ashby_salary(compensation):
    for part in (compensation or {}).get("summaryComponents") or []:
        if part.get("compensationType") == "Salary":
            return salary(part.get("minValue"), part.get("maxValue"), part.get("currencyCode"), period(part.get("interval")))
    return {}


def lever_salary(given):
    given = given or {}
    return salary(given.get("min"), given.get("max"), given.get("currency"), period(given.get("interval")))
