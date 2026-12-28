"""A short-lived per-account linear preference model over sparse dish features."""
import math
from collections import defaultdict
from datetime import timezone
from types import SimpleNamespace

HALF_LIFE_DAYS = 60
MAX_EXAMPLES = 128


def vector(dish, include_spice=True):
    """A unit vector makes the dot product between two dishes cosine similarity."""
    raw = {}
    metadata = (dish.attributes or {}).get("dataset_metadata") or {}
    for field, value, weight in (("cuisine", dish.cuisine, 1.2),
                                 ("meal", metadata.get("meal_type"), .6),
                                 ("category", metadata.get("category"), .9)):
        if value:
            raw[(field, value.casefold())] = weight
    for tag in dish.ingredients or ():
        if tag and tag.casefold() not in {"unknown", "n/a", "unlisted"}:
            raw[("ingredient", tag.casefold().strip())] = 1.
    for tag in metadata.get("taste_tags", []):
        raw[("taste", tag.casefold())] = .7
    spice = (dish.attributes or {}).get("spice")
    if include_spice and isinstance(spice, (int, float)) and 0 <= spice <= 10:
        raw[("spice", "low" if spice <= 3 else "medium" if spice <= 6 else "high")] = 1.
    norm = math.sqrt(sum(v * v for v in raw.values())) or 1.
    return {key: raw[key] / norm for key in sorted(raw)}


def feedback_target(event):
    if not (event.learning_context or {}).get("enabled", True):
        return None
    if event.kind == "reject":
        return -1.
    if event.rating in (1, 2, 3, 4, 5):
        return (event.rating - 3) / 2
    return {"like": 1., "dislike": -1., "save": .35}.get(event.kind)


def _utc(value):
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def fit(dishes, user_id, events, now, include_spice=True):
    """Approximate time-weighted ridge regression, with a zero prior."""
    if not user_id:
        return {}, 0
    by_id = {dish.id: dish for dish in dishes}
    latest = {}
    for event in events:
        if event.user_id != user_id or not event.created_at:
            continue
        snapshot = (event.learning_context or {}).get("dish")
        source = SimpleNamespace(**snapshot) if snapshot else by_id.get(event.dish_id)
        if source is None:
            continue
        target = feedback_target(event)
        if target is None:
            continue
        stamp = (_utc(event.created_at), event.id or 0)
        previous = latest.get(event.dish_id)
        if previous is None or stamp > previous[0]:
            latest[event.dish_id] = stamp, target, source
    examples = []
    recent = sorted(latest.items(), key=lambda item: (item[1][0], item[0]), reverse=True)
    for dish_id, ((date, _), target, source) in recent[:MAX_EXAMPLES]:
        age = max(0., (_utc(now) - date).total_seconds() / 86400)
        weight = 2 ** (-age / HALF_LIFE_DAYS)
        if weight >= .001 and target:
            examples.append((vector(source, include_spice), target, weight))
    if not examples:
        return {}, 0
    # Unit rows bound the Hessian norm by regularization + total observation weight.
    step = 1 / (1 + sum(weight for _, _, weight in examples))
    coefficients = {}
    for _ in range(24):
        gradient = defaultdict(float, coefficients)
        for row, y, weight in examples:
            residual = sum(coefficients.get(k, 0.) * v for k, v in row.items()) - y
            for key, value in row.items():
                gradient[key] += weight * residual * value
        coefficients = {k: coefficients.get(k, 0.) - step * g for k, g in gradient.items()}
    return coefficients, len(examples)


def personalize(result, dishes, profile, events, now, exploration, mode, *, learning_dishes=None):
    """Adjust only the caller's already-eligible rows. Never expand the candidate set."""
    if not result or not events:
        return
    include_spice = not (profile.feature_provenance or {}).get("spice")
    history = learning_dishes if learning_dishes is not None else dishes
    weights, count = fit(history, profile.user_id, events, now, include_spice)
    if not weights:
        return
    strength = min(1., count / 4) * (1 - .5 * min(1., max(0., exploration)))
    if mode in {"different", "surprise"}:
        strength *= .5
    by_id = {dish.id: dish for dish in dishes}
    for item in result:
        dish = by_id.get(item["dish_id"])
        if dish is None or item.get("components", {}).get("history") is not None:
            continue
        fields = vector(dish, include_spice)
        contributions = {key: weights.get(key, 0.) * value for key, value in fields.items()}
        signal = sum(contributions.values())
        before = item["match_percent"]
        after = max(0, min(100, round(before + 12 * strength * max(-1., min(1., signal)))))
        delta = after - before
        item["match_percent"] = after
        item["explanation"]["ranking_trace"]["feedback_model"] = {
            "method": "decayed_content_ridge_v1", "examples": count,
            "base_score": before, "adjustment": delta,
        }
        if delta:
            field, value = max(contributions, key=lambda key: contributions[key] * delta)
            item["why"].append(
                f"Your feedback on similar dishes adjusted this score by {delta:+d} points. "
                f"Strongest matching signal: {field} ({value})."
            )
