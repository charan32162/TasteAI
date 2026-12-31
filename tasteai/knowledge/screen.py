"""Check a single formulation against a Phase 4 intent. No ranking or menu inference."""

import re
from dataclasses import dataclass

from ..budget import price_allowed
from ..eligibility import preparation_supported, title_supported
from ..food_request import FoodIntent, split_exclusions
from . import Catalog, normalize
from .schema import Preparation

# Oiled wells and pressed dough in an oiled pan cannot support a
# blanket no-frying claim. Classify every stage before proving any method.
_FRYING = {"deep_fried", "pan_fried", "tempered", "sauteed", "oiled_mould", "pan_cooked",
           "fried_garnish", "fried_unspecified"}
_OTHER_STAGES = {"soaked", "blanched", "marinated", "fermented", "baked",
                 "griddled", "steamed", "grilled", "boiled", "ground", "roasted",
                 "leavened", "water_soaked", "yogurt_dressed", "pressure_cooked", "reduced",
                 "parboiled", "simmered", "layered", "dum_cooked", "rested"}


@dataclass(frozen=True)
class Screening:
    blockers: tuple[str, ...]
    review: str

    @property
    def eligible(self) -> bool:
        """Recipe-level gate only. A pending match is never released."""
        return self.review == "accepted" and not self.blockers


def _method_evidence(p: Preparation):
    methods = set(p.methods)
    # An unspecified fry proves frying, but cannot rule out immersion.
    deep_fried = "deep_fried" in methods
    if not deep_fried and "fried_unspecified" in methods:
        deep_fried = None
    return {
        "preparation_complete": p.methods_complete and methods <= _FRYING | _OTHER_STAGES,
        "deep_fried": deep_fried,
        "fried": bool(methods & _FRYING),
        "no_tempering": "tempered" not in methods and not any(
            c.role == "tempering" and c.state not in {"absent", "omitted"} for c in p.components),
        "no_filling": p.form != "filled" and not any(
            c.role == "filling" and c.state not in {"absent", "omitted"} for c in p.components),
        "no_fermentation": "fermented" not in methods,
        "no_marination": "marinated" not in methods and not any(
            c.role == "marinade" and c.state not in {"absent", "omitted"} for c in p.components),
        "filled": p.form == "filled" and any(c.role == "filling" and c.state == "present"
                                             for c in p.components),
        **{key: key in methods for key in ("baked", "grilled", "steamed", "fermented",
                                           "pan_cooked", "pan_fried", "tempered", "leavened",
                                           "marinated", "dum_cooked", "boiled", "parboiled", "roasted")},
    }


def _meets_band(p, feature, direction, text):
    # Phase 4's demo metadata shares a single crunch axis. Here the two
    # observations cannot stand in for one another.
    if feature == "crunch":
        dimensions = set()
        if re.search(r"\bcrisp(?:y)?\b", text):
            dimensions.add("exterior_crispiness")
        if re.search(r"\bcrunchy\b", text):
            dimensions.add("crunchiness")
    else:
        names = {"spice": "chilli_heat", "sweet": "sweetness", "sour": "tanginess"}
        dimensions = {names.get(feature, feature)}
    bands = {"high": {"high", "very_high"}, "low": {"low", "absent"}}.get(direction, set())
    accepted = {c.dimension for c in p.sensory if c.kind == "assessment" and
                c.review == "accepted" and c.band in bands}
    return bool(dimensions) and dimensions <= accepted


def screen(catalog: Catalog, key: str, intent: dict) -> Screening:
    """Explain hard-check failures for one selected recipe, even while review is pending."""
    request = FoodIntent.model_validate(intent, strict=True)
    p = catalog.preparations[key]
    composition = catalog.composition[key]
    blockers = []
    text = f" {normalize(request.target_text)} "
    if request.contradictions or request.unsupported_constraints or " oil free " in text:
        blockers.append("clarification_required")
    if p.review == "disputed":
        blockers.append("disputed")
    if intent.get("restaurant_discovery") or intent.get("location_requested"):
        blockers.append("offer_unverified")
    if request.meal_type and request.meal_type != p.meal:
        blockers.append("meal")
    if request.cuisine or intent.get("south_indian"):
        # Dish-level associations do not establish variant-specific geography.
        blockers.append("cuisine_unverified")
    # Resolve dish and variant names only outside negative operands.
    _, positive = split_exclusions(request.target_text, catalog)
    names = catalog.title_mentions(positive, request.required_ingredients)
    if not title_supported(p.name, intent) or any(
        catalog.preparation_names[name] != key if name in catalog.preparation_names
        else p.dish not in catalog.dish_ids(name) for name in names
    ):
        blockers.append("dish")

    diets = {d.replace("-", "_") for d in request.dietary_requirements}
    diets.update(d for d in ("vegan", "vegetarian", "non_vegetarian") if intent.get(d))
    if diets:
        if p.diet in {"unknown", "conflicting"}:
            blockers.append("diet_unverified")
        elif not all(composition.supports(d) and (d != "vegan" or p.diet == "vegan") for d in diets):
            blockers.append("diet_conflict")

    excluded = set(request.excluded_ingredients).union(intent.get("exclude_proteins", ()), intent.get("avoid", ()))
    for term in sorted(excluded):
        status = catalog.ingredient_status(key, term)
        if status == "present":
            blockers.append(f"ingredient_conflict:{term}")
        elif status != "absent":
            blockers.append(f"exclusion_unverified:{term}")
    for term in request.required_ingredients:
        if not catalog.has_ingredient(key, term):
            blockers.append(f"required_unverified:{term}")

    methods = _method_evidence(p)
    if " only steamed " in text and set(p.methods) - {"soaked", "ground", "fermented", "steamed"}:
        methods["steamed"] = False
    for method in request.preparation_restrictions:
        # Potential frying rules out "no frying" but does not prove "fried".
        unproven_fry = method == "fried" and not set(p.methods) & {"pan_fried", "deep_fried", "fried_unspecified"}
        if unproven_fry or not preparation_supported(methods, method):
            blockers.append(f"method_unverified:{method}")
    for feature, direction in request.mandatory_attributes.items():
        if not _meets_band(p, feature, direction, text):
            blockers.append(f"attribute_unverified:{feature}")
    # The snapshot has no offers. Never borrow prices from the demo catalog.
    if not price_allowed(intent, None):
        blockers.append("price_unverified")
    return Screening(tuple(blockers), p.review)
