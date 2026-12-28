import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from .eligibility import _DAIRY, _MEAT, _excluded_terms, _matches_term, _numeric_attribute, eligibility
from .food_request import NON_VEG, parse_intent
from .learning import personalize
from .models import Dish, FoodEvent, FoodMemory, TasteProfile

DEFAULT_WEIGHTS = {"taste": 0.28, "intent": 0.42, "history": 0.13, "price": 0.10, "novelty": 0.07}
DEFAULT_INTENT_WEIGHTS = {
    "protein": 1.0,
    "spice": 2.0,
    "crunch": 2.0,
    "filling": 2.0,
    "healthy": 1.5,
    "adventure": 1.0,
    "cuisine": 1.0,
    "liked_ingredient": 1.0,
    "sweet": 1.0,
    "sour": 1.0,
    "richness": 1.0,
    "smokiness": 1.0,
}
FEATURES = ("spice", "sweet", "sour", "salty", "richness", "oiliness", "smokiness", "crunch", "texture", "portion_size")
def _normalized_weights(environment_key: str, defaults: dict[str, float]) -> dict[str, float]:
    raw = os.getenv(environment_key)
    if not raw:
        return defaults.copy()
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict) or set(parsed) - set(defaults):
            raise ValueError
        values = {key: float(parsed.get(key, default)) for key, default in defaults.items()}
        if any(not math.isfinite(value) or value < 0 for value in values.values()):
            raise ValueError
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError(f"{environment_key} must be a JSON object of non-negative numbers") from error
    total = sum(values.values())
    if total <= 0:
        raise RuntimeError(f"At least one {environment_key} weight must be positive")
    return {key: value / total for key, value in values.items()}


def ranking_weights() -> dict[str, float]:
    return _normalized_weights("TASTEAI_RANKING_WEIGHTS", DEFAULT_WEIGHTS)


def intent_weights() -> dict[str, float]:
    return _normalized_weights("TASTEAI_INTENT_WEIGHTS", DEFAULT_INTENT_WEIGHTS)


def active_memories(memories: list[FoodMemory]) -> list[FoodMemory]:
    now = datetime.now(timezone.utc)
    return [memory for memory in memories if memory.expires_at is None or (memory.expires_at if memory.expires_at.tzinfo else memory.expires_at.replace(tzinfo=timezone.utc)) > now]


def is_exclusion(memory):
    return memory.permanence in {"explicit", "temporary"} and memory.subject != "spicy"


def capture_memory(text: str) -> tuple[str, str] | None:
    normalized = text.lower().strip()
    preference = re.fullmatch(
        r"(?:remember (?:that )?i dislike|no|avoid|without)\s+([a-z][a-z -]{0,35}?)"
        r"(?:\s+(?:today|for now|for this meal|just this time|tonight))?[.!]?", normalized)
    if preference and preference[1] not in {"spicy", "spicy food", "spice", "hot"}:
        subject = preference[1].strip()
        return subject, f"Asked to avoid {subject}."
    if re.fullmatch(r"i usually prefer less spicy food[.!]?", normalized):
        return "spicy", "Prefers milder food."
    temporary = re.search(r"\b(?:avoid|no)\s+(?:any\s+)?(?:spicy|spice|hot)(?:\s+food)?\s+(?:today|for now)\b", normalized)
    if temporary:
        return "spicy", "Asked to avoid spicy food temporarily."
    excluded = re.search(r"\b(?:never recommend|never suggest|do not recommend|don't recommend|avoid)\s+(?:me\s+)?([a-z][a-z -]{1,30})", normalized)
    if excluded:
        subject = excluded.group(1).strip(" .,!").split()[0]
        return subject, f"Explicitly asked to avoid {subject}."
    oily = re.search(r"\b([a-z][a-z ]{1,30})\s+(?:was|is)\s+too oily\b", normalized)
    if oily:
        subject = oily.group(1).strip().split()[-1]
        return subject, f"Previously said {subject} was too oily."
    return None


def update_profile_from_rating(profile: TasteProfile, dish: Dish, rating: int) -> None:
    if rating not in range(1, 6):
        return
    features = dict(profile.features)
    provenance = dict(profile.feature_provenance or {})
    direction = 1 if rating >= 4 else -1 if rating <= 2 else 0
    if direction:
        for feature in FEATURES:
            if provenance.get(feature) == "explicit":
                continue
            observed = _numeric_attribute(dish, feature)
            if observed is None:
                continue
            previous = int(features.get(feature, 5))
            delta = (observed - previous) * direction
            step = round(delta * 0.25)
            if delta and step == 0:
                step = 1 if delta > 0 else -1
            features[feature] = max(0, min(10, previous + step))
            if delta:
                provenance[feature] = "inferred"
    profile.features = features
    profile.feature_provenance = provenance
    if rating >= 4 and dish.cuisine not in profile.preferred_cuisines:
        profile.preferred_cuisines = [*profile.preferred_cuisines, dish.cuisine][:20]
    if rating >= 4:
        liked = {item.lower() for item in profile.liked_ingredients}
        profile.liked_ingredients = list(profile.liked_ingredients) + [item for item in dish.ingredients if item.lower() not in liked][:3]


def update_profile_from_feedback(profile: TasteProfile, action: str) -> str | None:
    adjustments = {
        "too_expensive": ("price_sensitivity", 1),
        "too_spicy": ("spice", -1),
        "not_spicy_enough": ("spice", 1),
        "too_oily": ("oiliness", -1),
    }
    change = adjustments.get(action)
    if change is None:
        return None
    feature, delta = change
    features = dict(profile.features)
    provenance = dict(profile.feature_provenance or {})
    if provenance.get(feature) == "explicit":
        return None
    previous = int(features.get(feature, 5))
    updated = max(0, min(10, previous + delta))
    features[feature] = updated
    if updated != previous:
        provenance[feature] = "learned"
    profile.features = features
    profile.feature_provenance = provenance
    return feature if updated != previous else None


def _score_intent(dish: Dish, intent: dict[str, Any], profile: TasteProfile, weights: dict[str, float]) -> float | None:
    signal_scores: dict[str, float] = {}
    if intent.get("protein"):
        signal_scores["protein"] = 100.0
    attribute_weights = {
        "spice": "spice",
        "crunch": "crunch",
        "portion_size": "filling",
        "oiliness": "healthy",
        "sweet": "sweet",
        "sour": "sour",
        "richness": "richness",
        "smokiness": "smokiness",
    }
    for feature, direction in intent.get("attribute_targets", {}).items():
        value = _numeric_attribute(dish, feature)
        if value is None:
            continue
        normalized = max(0.0, min(10.0, value))
        if direction == "high":
            score = min(100.0, normalized * (100.0 / 6.0))
        else:
            score = max(0.0, 100.0 - normalized * 25.0)
        signal_scores[attribute_weights.get(feature, feature)] = score
    if intent.get("adventure_level") == "high":
        adventure = _numeric_attribute(dish, "adventure")
        if adventure is not None:
            signal_scores["adventure"] = max(0.0, min(10.0, adventure)) * 10.0
    if profile.preferred_cuisines:
        signal_scores["cuisine"] = 100.0 if dish.cuisine in profile.preferred_cuisines else 0.0
    if profile.liked_ingredients:
        signal_scores["liked_ingredient"] = 100.0 if any(
            _matches_term(dish, item) for item in profile.liked_ingredients
        ) else 0.0
    if not signal_scores:
        return None
    denominator = sum(weights[key] for key in signal_scores)
    if denominator <= 0:
        return None
    return sum(signal * weights[key] for key, signal in signal_scores.items()) / denominator


def _intent_explanations(dish: Dish, intent: dict[str, Any]) -> list[str]:
    explanations = []
    if intent.get("protein"):
        explanations.append(f"Includes {intent['protein']} as requested.")
    spice = _numeric_attribute(dish, "spice")
    if intent.get("spice_level") and spice is not None:
        level = "high" if intent["spice_level"] == "high" else "low"
        explanations.append(f"You asked for {level}-spice food; its demo spice score is {spice:g}/10.")
    if intent.get("crunchy"):
        crunch = _numeric_attribute(dish, "crunch")
        if crunch is not None:
            explanations.append(f"You asked for crispy food; its demo crunch score is {crunch:g}/10.")
    portion = _numeric_attribute(dish, "portion_size")
    if intent.get("filling") and portion is not None:
        explanations.append(f"You asked for something filling; its demo portion-size score is {portion:g}/10.")
    attribute_labels = {
        "oiliness": "oiliness", "sweet": "sweetness", "sour": "sourness",
        "richness": "richness", "smokiness": "smokiness",
    }
    for feature, target in intent.get("attribute_targets", {}).items():
        if feature not in attribute_labels:
            continue
        value = _numeric_attribute(dish, feature)
        if value is not None:
            direction = "lower" if target == "low" else "higher"
            explanations.append(
                f"You asked for {direction} {attribute_labels[feature]}; "
                f"its demo score is {value:g}/10."
            )
    if intent.get("non_vegetarian"):
        explanations.append("Matches the catalog's non-vegetarian label.")
    if intent.get("vegetarian"):
        explanations.append("Matches the catalog's vegetarian label.")
    if intent.get("vegan"):
        explanations.append("No listed animal-derived ingredient appears in this fictional demo dish.")
    if intent.get("budget_max") is not None:
        if dish.price_inr is not None:
            bound = "inclusive" if intent.get("budget_max_inclusive", True) else "strict upper bound"
            explanations.append(f"Listed at ₹{dish.price_inr}, within your ₹{intent['budget_max']} budget ({bound}, demo price).")
    if intent.get("budget_target") is not None:
        if dish.price_inr is not None:
            explanations.append(f"Listed at ₹{dish.price_inr}; your soft price target was around ₹{intent['budget_target']}.")
    missing = [name for name in intent.get("attribute_targets", {}) if _numeric_attribute(dish, name) is None]
    if missing:
        labels = ", ".join(name.replace("_", " ") for name in missing)
        explanations.append(f"No verified value for {labels}. These qualities did not contribute to the score.")
    adventure = _numeric_attribute(dish, "adventure")
    if intent.get("adventure_level") == "high" and adventure is not None:
        explanations.append(f"Its demo adventure score is {adventure:g}/10.")
    return explanations


def rank_dishes(
    dishes: list[Dish],
    profile: TasteProfile,
    events: list[FoodEvent],
    memories: list[FoodMemory],
    intent: dict[str, Any],
    exploration: float = 0.3,
    limit: int = 10,
    diagnostics: dict | None = None,
    *, learning_dishes=None,
) -> list[dict[str, Any]]:
    weights = ranking_weights()
    events = [event for event in events if event.user_id == profile.user_id
              and (event.learning_context or {}).get("enabled", True)]
    memories = [m for m in memories if m.user_id == profile.user_id]
    known = {event.dish_id for event in events if event.kind in {"tried", "like", "dislike"}}
    mode = intent.get("recommendation_mode", "auto")
    now = datetime.now(timezone.utc)
    rejected_recent = {
        event.dish_id for event in events
        if event.kind == "reject" and event.created_at.replace(tzinfo=timezone.utc) >= now - timedelta(days=14)
    }
    ratings: dict[str, list[int]] = {}
    for event in events:
        if event.rating is not None:
            ratings[event.dish_id] = [event.rating]
    live_memories = active_memories(memories)
    excluded = [*intent.get("avoid", []), *profile.disliked_ingredients]
    excluded.extend(m.subject for m in live_memories if is_exclusion(m))
    dietary_terms = {item.strip().lower() for item in profile.dietary_restrictions}
    profile_unsupported = [
        term for term in dietary_terms
        if term not in {"vegetarian", "vegan", "plant-based"}
    ]
    if not intent.get("spice_level") and any(m.subject == "spicy" for m in live_memories):
        intent = {**intent, "spice_level": "low", "attribute_targets": {**intent.get("attribute_targets", {}), "spice": "low"}}
    budget = intent.get("budget_max")
    if intent.get("unsupported_constraints") or intent.get("contradictions") or profile_unsupported:
        return []
    vegan = intent.get("vegan") or bool(dietary_terms & {"vegan", "plant-based"})
    vegetarian = vegan or intent.get("vegetarian") or "vegetarian" in dietary_terms
    if vegetarian:
        excluded.extend(_MEAT | {"egg"})
    if vegan:
        excluded.extend(_DAIRY | {"honey"})
    blocked_terms = _excluded_terms([*excluded, *intent.get('exclude_proteins', [])])
    blocked_phrases = {term for term in blocked_terms if not term.isalnum()}
    cheapest = min((d.price_inr for d in dishes if d.price_inr is not None), default=None) if intent.get("affordable") else None
    scoring_weights = intent_weights()
    active_features = [name for name in FEATURES
                       if (profile.feature_provenance or {}).get(name) in {"explicit", "inferred", "legacy", "learned"}
                       and name in profile.features]
    result = []
    for dish in dishes:
        failure = eligibility(dish, intent, vegetarian=vegetarian, vegan=vegan,
                              blocked_terms=blocked_terms, blocked_phrases=blocked_phrases,
                              diagnostics=diagnostics)
        if failure:
            if diagnostics is not None:
                reasons = diagnostics.setdefault("excluded", {})
                reasons[failure] = reasons.get(failure, 0) + 1
            continue
        price = dish.price_inr
        known_features = [
            (feature, _numeric_attribute(dish, feature))
            for feature in active_features
        ]
        known_features = [
            (feature, value) for feature, value in known_features if value is not None
        ]
        taste = (
            max(0.0, 100.0 - sum(
                abs(float(profile.features.get(feature, 5)) - value)
                for feature, value in known_features
            ) * 12.5 / len(known_features))
            if known_features else None
        )
        intent_score = _score_intent(dish, intent, profile, scoring_weights)
        dish_ratings = ratings.get(dish.id, [])
        history_score = sum(dish_ratings) * 20 / len(dish_ratings) if dish_ratings else None
        if dish.id in rejected_recent:
            history_score = min(history_score if history_score is not None else 50.0, 8.0)
        if price is None:
            price_score = None
        elif budget is None or intent.get("budget_target") is not None:
            target_price = intent.get("budget_target")
            if target_price is None and intent.get("affordable"):
                target_price = cheapest
            price_origin = (profile.feature_provenance or {}).get("price_sensitivity")
            if (target_price is None and "price_sensitivity" in profile.features
                    and price_origin in {"explicit", "learned", "legacy", "inferred"}):
                target_price = 350 - 25 * profile.features["price_sensitivity"]
            price_score = (max(0.0, 100.0 - abs(price - target_price) * 0.35)
                           if target_price is not None else None)
        else:
            price_score = max(0.0, 100.0 - (price / budget) * 35.0)
        novelty_score = 18.0 if dish.id in known else 100.0
        if mode == "usual":
            novelty_score = 100.0 if dish.id in known else 62.0
        elif mode in {"different", "surprise"}:
            novelty_score = 0.0 if dish.id in known else 100.0
            if dish.id in known:
                history_score = min(history_score if history_score is not None else 50.0, 20.0)
        if dish.id in rejected_recent:
            novelty_score = min(novelty_score, 0.0)
        blended_weights = dict(weights)
        has_explicit_intent = any((
            intent.get("protein"), intent.get("spice_level"), intent.get("crunchy"),
            intent.get("filling"), intent.get("healthy"), intent.get("adventure_level") == "high",
            intent.get("attribute_targets"),
        ))
        shift = max(0.0, min(1.0, exploration)) * (0.02 if has_explicit_intent else 0.06)
        blended_weights["novelty"] += shift
        blended_weights["taste"] -= shift
        inferred_penalty = 0.0
        for memory in live_memories:
            if memory.permanence != "inferred":
                continue
            if _matches_term(dish, memory.subject):
                inferred_penalty = max(inferred_penalty, 24.0)
            if memory.subject.lower() == "oily" and dish.attributes.get("oiliness", 0) >= 7:
                inferred_penalty = max(inferred_penalty, 18.0)
        if taste is not None:
            taste = max(0.0, taste - inferred_penalty)
        components = {
            "taste": round(taste) if taste is not None else None,
            "intent": round(intent_score) if intent_score is not None else None,
            "history": round(history_score) if history_score is not None else None,
            "price": round(price_score) if price_score is not None else None,
            "novelty": round(novelty_score),
        }
        available_weight = sum(
            blended_weights[key] for key in components if components[key] is not None
        )
        match = round(sum(
            components[key] * blended_weights[key]
            for key in components if components[key] is not None
        ) / available_weight) if available_weight else 0
        explanations = _intent_explanations(dish, intent)
        if mode == "usual" and dish.id in known:
            explanations.append("This is close to foods you have previously tried or liked.")
        elif mode in {"different", "surprise"} and dish.id not in known:
            explanations.append("This keeps your hard constraints while exploring beyond your recent choices.")
        if dish_ratings:
            explanations.append(f"Your latest rating for this dish was {dish_ratings[-1]}/5.")
        if profile.preferred_cuisines and dish.cuisine in profile.preferred_cuisines:
            explanations.append(f"{dish.cuisine} is in your preferred cuisines.")
        matched_likes = [item for item in profile.liked_ingredients if _matches_term(dish, item)]
        if matched_likes:
            explanations.append(f"Contains an ingredient you like: {matched_likes[0]}.")
        closest_features = sorted(
            (feature for feature, _ in known_features),
            key=lambda feature: abs(
                float(profile.features.get(feature, 5)) - float(dish.attributes[feature])
            ),
        )[:2]
        explanations.extend(
            f"Compared your {feature.replace('_', ' ')} level "
            f"({profile.features.get(feature, 5)}/10 vs demo {dish.attributes[feature]}/10; "
            f"{(profile.feature_provenance or {}).get(feature)} preference)."
            for feature in closest_features
        )
        if not explanations:
            explanations.append("Ranked from available menu data; unverified attributes were not scored.")
        explanation = {
            "summary": explanations[0] if explanations else "Ranked from available menu data.",
            "facts": explanations,
            "ranking_trace": {
                "mode": mode,
                "components": components,
                "weights": blended_weights,
                "hard_constraints_applied": True,
            },
            "citations": [{
                "source_label": dish.source_label,
                "restaurant": dish.restaurant.name,
                "dish_id": dish.id,
            }],
        }
        result.append({
            "dish_id": dish.id, "name": dish.name, "description": dish.description,
            "cuisine": dish.cuisine, "price_inr": dish.price_inr, "vegetarian": dish.vegetarian,
            "ingredients": dish.ingredients, "attributes": dish.attributes,
            "restaurant": dish.restaurant.name, "source_label": dish.source_label,
            "eligibility_scope": "synthetic_tags" if "demo" in dish.source_label.lower() else "catalog",
            "price_source": "synthetic" if "demo" in dish.source_label.lower() else "unverified",
            "match_percent": match, "components": components, "why": explanations,
            "explanation": explanation,
            "confidence_label": "heuristic estimate",
        })
    personalize(result, dishes, profile, events, now, exploration, mode, learning_dishes=learning_dishes)
    ranked = sorted(result, key=lambda item: (-item["match_percent"], item["name"], item["dish_id"]))
    if mode not in {"different", "surprise"}:
        return ranked[:limit]
    return diversify(ranked, limit)


def diversify(ranked, limit):
    """Promote unseen cuisines within three match points, preserving the first pick."""
    ranked = list(ranked)
    chosen = []
    seen = set()
    for _ in range(min(limit, len(ranked))):
        floor = ranked[0]["match_percent"] - 3
        index = next((i for i, row in enumerate(ranked)
                      if row["match_percent"] >= floor and row["cuisine"] not in seen), 0)
        row = ranked.pop(index)
        seen.add(row["cuisine"])
        row["explanation"]["ranking_trace"]["diversity_promoted"] = bool(index)
        if index:
            row["why"].append("Adds another cuisine within three points of the best remaining match.")
        chosen.append(row)
    return chosen


def group_recommendations(
    dishes: list[Dish],
    participants: list[dict[str, Any]],
    current_profile: TasteProfile,
    current_memories: list[FoodMemory],
) -> dict[str, Any]:
    supported_restrictions = {"vegetarian", "vegan", "plant-based"}
    unsupported = {}
    for person in participants:
        restrictions = {item.lower() for item in person["dietary_restrictions"]}
        if person["use_my_taste_profile"]:
            restrictions.update(item.lower() for item in current_profile.dietary_restrictions)
        unsupported[person["name"]] = sorted(restrictions - supported_restrictions)
    unsupported = {name: restrictions for name, restrictions in unsupported.items() if restrictions}
    if unsupported:
        return {
            "recommendations": [],
            "unsupported_restrictions": unsupported,
            "no_compatible_options": True,
        }

    by_restaurant: dict[str, list[Dish]] = {}
    for dish in dishes:
        by_restaurant.setdefault(dish.restaurant_id, []).append(dish)
    recommendations = []
    for restaurant_dishes in by_restaurant.values():
        member_picks = []
        member_scores = []
        for person in participants:
            uses_profile = person["use_my_taste_profile"]
            profile = current_profile if uses_profile else TasteProfile(
                user_id=current_profile.user_id,
                features={feature: 5 for feature in FEATURES},
                preferred_cuisines=[],
                liked_ingredients=[],
                disliked_ingredients=[],
                dietary_restrictions=[],
            )
            restrictions = {item.lower() for item in person["dietary_restrictions"]}
            if uses_profile:
                restrictions.update(item.lower() for item in profile.dietary_restrictions)
            intent = parse_intent(person["query"], person["budget_max"])
            intent["vegan"] = intent["vegan"] or bool(restrictions & {"vegan", "plant-based"})
            intent["vegetarian"] = intent["vegetarian"] or bool(restrictions & {"vegetarian", "vegan", "plant-based"})
            intent["avoid"] = sorted(set(intent["avoid"]) | {
                item.lower() for item in person["ingredient_exclusions"]
            })
            if uses_profile:
                intent["avoid"] = sorted(set(intent["avoid"]) | {
                    item.lower() for item in profile.disliked_ingredients
                })
            ranked = rank_dishes(
                restaurant_dishes,
                profile,
                [],
                current_memories if uses_profile else [],
                intent,
                exploration=0.3,
                limit=len(restaurant_dishes),
            )
            if not ranked:
                member_picks = []
                break
            pick = ranked[0]
            member_picks.append({
                "attendee": person["name"],
                "dish_id": pick["dish_id"],
                "dish_name": pick["name"],
                "price_inr": pick["price_inr"],
                "match_percent": pick["match_percent"],
                "vegetarian": pick["vegetarian"],
                "source_label": pick["source_label"],
            })
            member_scores.append(pick["match_percent"])
        if len(member_picks) != len(participants):
            continue
        average_score = sum(member_scores) / len(member_scores)
        balanced_score = round(average_score * 0.7 + min(member_scores) * 0.3)
        restaurant = restaurant_dishes[0].restaurant
        recommendations.append({
            "restaurant_id": restaurant.id,
            "restaurant": restaurant.name,
            "source_label": restaurant.source_label,
            "match_percent": balanced_score,
            "confidence_label": "heuristic group estimate",
            "attendee_count": len(participants),
            "menu_options": member_picks,
        })
    recommendations.sort(key=lambda item: (-item["match_percent"], item["restaurant"]))
    return {
        "recommendations": recommendations[:8],
        "unsupported_restrictions": {},
        "no_compatible_options": not recommendations,
    }


def taste_transfer_comparison(
    dish: Dish,
    profile: TasteProfile,
    friend_features: dict[str, int],
    friend_rating: int,
) -> dict[str, Any]:
    known = [f for f in FEATURES if f in profile.features and
             (profile.feature_provenance or {}).get(f) in {"explicit", "inferred", "learned", "legacy"}]
    shared = [feature for feature in known if feature in friend_features]
    if not shared:
        return {
            "dish_id": dish.id,
            "dish_name": dish.name,
            "friend_rating": friend_rating,
            "similarity_percent": None,
            "estimated_you_match_percent": None,
            "shared_features": [],
            "different_features": [],
            "confidence_label": "insufficient shared taste features",
        }
    differences = {
        feature: abs(int(profile.features.get(feature, 5)) - friend_features[feature])
        for feature in shared
    }
    similarity = round(100 - sum(differences.values()) * 10 / len(differences))
    dish_distances = [
        abs(profile.features[feature] - value) for feature in known
        if (value := _numeric_attribute(dish, feature)) is not None
    ]
    estimated_match = round(100 - sum(dish_distances) * 10 / len(dish_distances)) if dish_distances else None
    feature_details = [
        {
            "feature": feature,
            "your_level": int(profile.features.get(feature, 5)),
            "friend_level": friend_features[feature],
            "difference": differences[feature],
        }
        for feature in shared
    ]
    return {
        "dish_id": dish.id,
        "dish_name": dish.name,
        "friend_rating": friend_rating,
        "similarity_percent": max(0, min(100, similarity)),
        "estimated_you_match_percent": estimated_match,
        "shared_features": [item for item in feature_details if item["difference"] <= 2],
        "different_features": [item for item in feature_details if item["difference"] > 2],
        "confidence_label": "heuristic estimate, not a calibrated prediction",
    }


ASPECT_TERMS = {
    "taste": ("flavor", "flavour", "tasty", "bland", "delicious"),
    "spice": ("spicy", "mild", "chilli", "chili", "peppery"),
    "freshness": ("fresh", "stale"),
    "quantity": ("portion", "quantity", "generous", "small serving"),
    "oiliness": ("oily", "greasy", "too much oil"),
    "texture": ("crispy", "crunchy", "soggy", "tender"),
    "value": ("value", "overpriced", "worth the price"),
}


def analyze_review_excerpts(excerpts: list[str]) -> dict[str, Any]:
    aspects = {}
    for aspect, terms in ASPECT_TERMS.items():
        evidence = [excerpt for excerpt in excerpts if any(term in excerpt.lower() for term in terms)]
        if evidence:
            aspects[aspect] = {"mentions": len(evidence), "evidence": evidence}
    return {"source": "caller-supplied excerpts", "review_count": len(excerpts), "aspects": aspects}
