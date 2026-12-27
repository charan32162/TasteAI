"""Catalog-only filters. Never use similarity to bypass rank_dishes eligibility."""
from .models import Dish
from .schemas import FoodSearchRequest


def pantry_match(ingredients: list[str], available: set[str]) -> dict:
    present, missing = [], []
    for tag in dict.fromkeys(ingredients):
        (present if tag.strip().casefold() in available else missing).append(tag)
    total = len(present) + len(missing)
    return {"available": present, "missing": missing,
            "coverage": round(100 * len(present) / total) if total else None}


def shortlist(dishes: list[Dish], body: FoodSearchRequest):
    available = {item.casefold() for item in body.pantry}
    candidates, coverage = [], {}
    for dish in dishes:
        metadata = dish.attributes.get("dataset_metadata")
        if not metadata or dish.id == body.similar_to:
            continue
        if body.cuisine and body.cuisine.casefold() != dish.cuisine.casefold():
            continue
        if body.meal and body.meal != metadata["meal_type"]:
            continue
        if available:
            match = pantry_match(dish.ingredients, available)
            if not match["available"]:
                continue
            coverage[dish.id] = match
        candidates.append(dish)
    return candidates, coverage


def order_matches(rows, coverage, seed, limit):
    if not rows:
        return []
    if seed:
        from .lab import similar_scores
        scores = similar_scores(seed.id)
        if not scores:
            return []
    for row in rows:
        if coverage:
            row["pantry"] = coverage[row["dish_id"]]
        if seed:
            ingredients = set(row["ingredients"])
            reference = set(seed.ingredients)
            common = ingredients & reference
            overlap = len(common) / max(1, len(ingredients | reference))
            cosine = max(0, scores.get(row["dish_id"], 0))
            same_cuisine = row["cuisine"] == seed.cuisine
            similarity = .65 * cosine + .25 * overlap + .10 * same_cuisine
            row["similarity"] = {
                "reference": seed.name, "score": round(float(similarity), 4),
                "shared": sorted(common), "same_cuisine": same_cuisine,
            }
    # Python's stable sort retains the personalized ordering within ties.
    rows.sort(key=lambda row: (-row.get("pantry", {}).get("coverage", 0),
                               -row.get("similarity", {}).get("score", 0)))
    return rows[:limit]


def named_candidates(dishes, intent):
    """Resolve the original dish phrase separately from comma-separated refinements."""
    import re
    from .evidence_discovery import extract_requested_dish
    from .rag import _terms

    first = intent["query"].split(",", 1)[0]
    if re.search(r"\b(?:lekunda|vaddu)\b", first, re.I):
        return dishes, False
    first = re.sub(r"\b(?:only )?south indian\b", " ", first, flags=re.I)
    if not first or intent["recommendation_mode"] != "auto":
        return dishes, False
    # Exclusions must never turn into positive search terms.
    first = re.split(r"\b(?:avoid|never|without|no|exclude|skip|not|don't)\b", first, flags=re.I)[0]
    phrase = extract_requested_dish(first, intent)
    ignored = {"dinner", "lunch", "breakfast", "snack", "dessert", "beverage", "snacks",
               "with", "and", "or", "less", "more", "very", "extra", "high", "low", "oil",
               "meal", "meals", "new", "options", "anything", "menu", "dishes", "show",
               "enjoy", "usually", "usual", "make", "cook", "much", "best", "budget", "taste"}
    tokens = set(_terms(phrase)) - ignored
    if not tokens or intent["unsupported_constraints"] or intent["contradictions"]:
        return dishes, False
    # Prefer a complete title over broad category matches. A strict price or
    # exclusion can still remove that exact title in the eligibility pass.
    exact = []
    matches = []
    for dish in dishes:
        title = set(_terms(dish.name))
        if title == tokens:
            exact.append(dish)
        elif tokens <= title | set(_terms(" ".join([dish.cuisine, *dish.ingredients]))):
            matches.append(dish)
    if exact or matches:
        return exact or matches, True
    if not intent["protein"] and not intent["dish_terms"] and not intent["attribute_targets"] and not intent["avoid"]:
        return [], True
    return dishes, False
