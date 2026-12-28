"""Replay feedback from a stable base. Only the current account's rows are read."""
from copy import deepcopy
from types import SimpleNamespace

from sqlalchemy import select, update

from .engine import update_profile_from_feedback, update_profile_from_rating
from .models import FoodEvent, TasteProfile, utc_now

BASE_FIELDS = ("features", "feature_provenance", "preferred_cuisines", "liked_ingredients")
ACTIONS = {"too_spicy": "spice", "not_spicy_enough": "spice",
           "too_expensive": "price_sensitivity", "too_oily": "oiliness"}


def lock_profile(db, user_id):
    # Serialize read / modify / write in both SQLite and PostgreSQL.
    db.execute(update(TasteProfile).where(TasteProfile.user_id == user_id).values(updated_at=utc_now()))
    return db.get(TasteProfile, user_id, populate_existing=True)


def base_for(profile):
    if profile.learning_base is not None:
        return deepcopy(profile.learning_base)
    base = {key: deepcopy(getattr(profile, key)) for key in BASE_FIELDS}
    # A legacy materialized value has no reconstructible event-to-feature map.
    for name, origin in base["feature_provenance"].items():
        if origin in {"inferred", "learned"}:
            base["feature_provenance"][name] = "legacy"
    return base


def snapshot(dish, evidence, action, enabled):
    context = {"enabled": enabled, "action": action}
    if not enabled:
        return context
    if dish:
        context["dish"] = {"id": dish.id, "ingredients": dish.ingredients, "cuisine": dish.cuisine,
                           "attributes": dish.attributes}
    context["priced"] = (dish.price_inr is not None if dish else
                         evidence.price_state == "known" and evidence.price_amount is not None)
    return context


def replay(db, profile, changed_id=None):
    """Rebuild bounded display values. Corrections supersede a prior rating of the same dish."""
    base = base_for(profile)
    if profile.learning_base is None:
        profile.learning_base = base
    for key in BASE_FIELDS:
        setattr(profile, key, deepcopy(base[key]))
    db.flush()
    events = db.scalars(select(FoodEvent).where(
        FoodEvent.user_id == profile.user_id,
        FoodEvent.learning_context.is_not(None),
        FoodEvent.kind != "save",
    ).order_by(FoodEvent.created_at, FoodEvent.id)).all()
    latest = {e.dish_id: e.id for e in events if e.rating is not None and (e.learning_context or {}).get("enabled")}
    directions = set()
    changed = None
    for event in events:
        ctx = event.learning_context or {}
        if not ctx.get("enabled"):
            continue
        data = ctx.get("dish")
        if data and event.rating is not None and latest[event.dish_id] == event.id:
            update_profile_from_rating(profile, SimpleNamespace(**data), event.rating)
        feature = ACTIONS.get(event.kind)
        if feature is None:
            continue
        if feature == "price_sensitivity":
            if not ctx.get("priced"):
                continue
        elif not data or data["attributes"].get(feature) is None:
            continue
        if feature == "spice":
            directions.add(event.kind)
        learned = update_profile_from_feedback(profile, event.kind)
        if event.id == changed_id:
            changed = learned
    if len(directions) == 2 and base["feature_provenance"].get("spice") != "explicit":
        profile.features = {**profile.features, "spice": base["features"]["spice"]}
        profile.feature_provenance = {**profile.feature_provenance, "spice": "mixed"}
        if changed == "spice":
            changed = None
    for field in base.get("locked_lists", []):
        setattr(profile, field, list(base[field]))
    return changed


def apply_settings(db, profile, body):
    base = base_for(profile)
    if body.features is not None:
        base["features"].update(body.features)
        base["feature_provenance"].update(dict.fromkeys(body.features, "explicit"))
    for key in ("preferred_cuisines", "liked_ingredients"):
        value = getattr(body, key)
        if value is not None:
            base[key] = value
            base["locked_lists"] = sorted({*base.get("locked_lists", []), key})
    for key in ("disliked_ingredients", "dietary_restrictions", "learning_enabled"):
        if getattr(body, key) is not None:
            setattr(profile, key, getattr(body, key))
    profile.learning_base = base
    replay(db, profile)
