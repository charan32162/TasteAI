"""Parse rupee amounts once, before dish-name and exclusion extraction."""
import re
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


def parse_budget(text, ceiling=None):
    """Intersect hard limits. An approximate target never loosens a hard cap."""
    floors, limits, targets = [], [], []
    if ceiling is not None:
        limits.append(ceiling)

    def interval(match):
        floors.append(_amount(match[1]))
        limits.append(_amount(match[2]))
        return " "

    def limit(match):
        amount = _amount(match[2] or match[3])
        if match[1] in {"around", "about", "roughly"}:
            targets.append(amount)
        else:
            limits.append(amount - int(match[1] == "less than"))
        return " "

    # A head count is never the price of a dish. Do not infer a group
    # allocation from a total. The catalog prices individual dishes.
    text = re.sub(r"\bfor\s+\d+\s+(?:people|persons?|guests?|diners?)\b", " ", text)
    text = re.sub(r"\bper (?:person|dish|head)\b", " ", text)
    try:
        if re.search(r"(?:-\s*(?:₹|rs\.?|inr)\s*\d|\d,\s+\d|\d\s+(?:lakh|crore)\b)", text):
            raise ValueError
        clean = _RANGE.sub(interval, text)
        clean = re.sub(rf"(?<![\w.,])({_AMOUNT})\s+to\s+({_AMOUNT})", interval, clean)
        clean = _LIMIT.sub(limit, clean)
        low, high = max(floors, default=None), min(limits, default=None)
        if high is not None and high < (low or 1):
            raise ValueError
        if re.search(r"₹|\binr\b|\b(?:between|from)\s*\d|\d\s*(?:lakh|crore)\b", clean):
            raise ValueError
        return clean, low, high, targets[-1] if targets and high is None else None, False
    except ValueError:
        return text, None, ceiling, None, True
