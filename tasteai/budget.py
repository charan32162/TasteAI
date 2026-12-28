"""Parse rupee amounts once, before dish-name and exclusion extraction."""
import re
from dataclasses import dataclass
from decimal import Decimal

# Consume the entire numeric token, even when grouping is invalid. A comma
# between separate refinements ("under 400, under 250") is not a digit.
_NUMBER = r"(?:₹|rs\.?|inr)?\s*-?\s*\d(?:[\d,.]*\d)?k?"
_AMOUNT = rf"(?:{_NUMBER})(?:\s*rupees?)?(?![\w]|[.,]\d)"
_RANGE = re.compile(rf"\b(?:between|from)\s*({_AMOUNT})\s*(?:and|to)\s*({_AMOUNT})")
_LIMIT = re.compile(
    rf"\b(under|below|up to|upto|within|max(?:imum)?|no more than|not more than|"
    rf"less than|budget(?:\s+of)?|for|around|about|roughly)\s*({_AMOUNT})"
    rf"|((?:₹|\b(?:rs\.?|inr))\s*-?\s*\d(?:[\d,.]*\d)?k?\b"
    rf"|\b\d(?:[\d,.]*\d)?(?:k\b|\s*rupees?\b))"
)
_VALID = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,3})?k?")


def _amount(raw):
    value = re.sub(r"₹|rs\.?|inr|rupees?|\s", "", raw)
    if not _VALID.fullmatch(value):
        raise ValueError
    amount = Decimal(value.rstrip("k").replace(",", "")) * (1000 if value.endswith("k") else 1)
    if not 0 < amount <= 100000 or amount != int(amount):
        raise ValueError
    return int(amount)


@dataclass(frozen=True)
class Budget:
    cleaned: str
    minimum: int | None = None
    maximum: int | None = None
    target: int | None = None
    invalid: bool = False
    inclusive: bool = True
    scope: str = "dish"


def price_allowed(intent, price, *, high=None):
    """Cover the entire offered range. Never round fractional menu prices."""
    lower, upper = intent.get("budget_min"), intent.get("budget_max")
    if "budget" in intent.get("contradictions", ()):
        return False
    if lower is None and upper is None:
        return True
    if price is None or intent.get("budget_scope") == "group":
        return False
    low = Decimal(str(price))
    high = Decimal(str(high)) if high is not None else low
    if not low.is_finite() or not high.is_finite() or high < low or low < 0:
        return False
    if lower is not None and low < lower:
        return False
    if upper is None:
        return True
    return high <= upper if intent.get("budget_max_inclusive", True) else high < upper


def parse_bounds(text, ceiling=None, *, marker=" "):
    """Intersect hard limits. An approximate target never loosens a hard cap."""
    floors, limits, targets = [], [], []
    if ceiling is not None:
        limits.append((ceiling, True))

    def interval(match):
        floors.append(_amount(match[1]))
        limits.append((_amount(match[2]), True))
        return marker

    def limit(match):
        amount = _amount(match[2] or match[3])
        if match[1] in {"around", "about", "roughly"}:
            targets.append(amount)
        else:
            limits.append((amount, match[1] not in {"under", "below", "less than"}))
        return marker

    headcount = r"\bfor\s+(?:\d+|two|three|four|five|six)(?:\s+(?:people|persons?|guests?|diners?))?\b"
    per_person = re.search(r"\bper (?:person|head)|\beach person\b", text)
    per_dish = re.search(r"\bper dish\b", text)
    group = re.search(r"\b(?:total|group|altogether|for (?:the )?(?:family|group))\b", text)
    # "dinner for 200" retains the existing price meaning. A headcount is
    # explicit with a people unit, or when it accompanies a separate amount.
    count = re.search(headcount, text)
    if count and count[0].split()[-1].isdigit() and not (
        ceiling or _LIMIT.search(text[:count.start()] + text[count.end():])
    ):
        count = None
    if count:
        text = text[:count.start()] + marker + text[count.end():]
    scope = "person" if per_person else "dish" if per_dish else "group" if count or group else "dish"
    text = re.sub(r"\bper (?:person|dish|head)\b", " ", text)
    text = re.sub(rf"({_AMOUNT})\s+lopala\b", r" under \1 ", text)
    try:
        if (group and (per_person or per_dish)) or (per_person and per_dish):
            raise ValueError
        if re.search(r"(?:-\s*(?:₹|rs\.?|inr)\s*\d|\d,\s+\d|\d\s+(?:lakh|crore)\b)", text):
            raise ValueError
        clean = _RANGE.sub(interval, text)
        clean = re.sub(rf"(?<![\w.,])({_AMOUNT})\s+to\s+({_AMOUNT})", interval, clean)
        clean = _LIMIT.sub(limit, clean)
        low = max(floors, default=None)
        high, inclusive = min(limits, default=(None, True))
        if high is not None and (high < (low or 0) or high == low and not inclusive):
            raise ValueError
        if re.search(r"₹|\binr\b|\b(?:between|from)\s*\d|\d\s*(?:lakh|crore)\b", clean):
            raise ValueError
        target = targets[-1] if targets else None
        if target is not None and (target < (low or 0) or
                                   high is not None and (target > high or target == high and not inclusive)):
            target = None
        return Budget(clean, low, high, target, inclusive=inclusive, scope=scope)
    except ValueError:
        return Budget(text, maximum=ceiling, invalid=True, scope=scope)


def parse_budget(text, ceiling=None):
    """Legacy tuple for callers that only need cleaned search text."""
    b = parse_bounds(text, ceiling)
    return b.cleaned, b.minimum, b.maximum, b.target, b.invalid
