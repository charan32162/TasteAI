"""Evidence-aware screening shared by discovery and approved menu search."""
from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import TYPE_CHECKING

from .budget import price_allowed
from .food_request import MEAT_PROTEINS, PROTEINS

if TYPE_CHECKING:
    from .models import Dish


def _numeric_attribute(dish: Dish, feature: str) -> float | None:
    value = dish.attributes.get(feature)
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and 0 <= number <= 10 else None


def _matches_term(dish: Dish, term: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", " ", term.lower()).strip()
    if not normalized:
        return False
    haystack = " ".join((dish.name, dish.description, *dish.ingredients)).lower()
    normalized_haystack = re.sub(r"[^a-z0-9]+", " ", haystack)
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(normalized)}(?![a-z0-9])", normalized_haystack))


# Conservative evidence matching for exclusions only. A category match
# does not establish that an unlisted allergen is absent.
_DAIRY = {"butter", "cheese", "cream", "curd", "ghee", "milk", "paneer",
          "whey", "yogurt", "yoghurt", "casein", "khoya", "malai"}
_MEAT = set(MEAT_PROTEINS) | {"lamb", "meat", "lard", "gelatin", "bacon",
                                "salmon", "tuna", "anchovy", "crab", "duck"}
_EXCLUSION_GROUPS = {
    "dairy": _DAIRY,
    "meat": _MEAT,
    "nuts": {"nut", "peanut", "groundnut", "cashew", "walnut", "almond", "pistachio", "hazelnut"},
    "peanut": {"groundnut", "peanut"},
    "soy": {"soy", "soya", "tofu", "tempeh", "edamame"},
    "chili": {"chilli", "chili", "chillies", "chilies"},
}


def _variants(term: str) -> set[str]:
    term = term.strip().lower()
    if term in {"tomato", "potato", "tomatoes", "potatoes"}:
        root = term.removesuffix("es")
        return {root, root + "es"}
    root = term.removesuffix("s")
    return {root, root + "s"}


def _excluded_terms(terms: list[str]) -> set[str]:
    expanded = set()
    for term in terms:
        variants = _variants(term)
        for group, members in _EXCLUSION_GROUPS.items():
            if group in variants or (group in {"peanut", "chili"} and members & variants):
                variants.update(members)
        for variant in variants:
            expanded.update(_variants(variant))
    return expanded


_PROTEIN_ALIASES = {alias: protein for protein in PROTEINS for alias in _variants(protein)}


@lru_cache(maxsize=1536)
def _catalog_tokens(evidence):
    return frozenset(re.findall(r"[a-z0-9]+", normalize_compounds(evidence)))


def _dish_proteins(dish: Dish, tokens: set[str]) -> set[str]:
    metadata_protein = dish.attributes.get("protein")
    proteins = {str(metadata_protein).lower()} if metadata_protein else set()
    proteins.update(_PROTEIN_ALIASES[token] for token in tokens if token in _PROTEIN_ALIASES)
    if "prawns" in proteins:
        proteins.add("shrimp")
    if "shrimp" in proteins:
        proteins.add("prawns")
    return proteins



def normalize_compounds(text):
    # Keep the modifier for coconut exclusions, avoid creating a dairy token.
    return re.sub(r"\b(coconut|oat|almond|soy|rice|cashew)[ -]+(?:milk|cream)\b",
                  r"\1 plantmilk", text.casefold())


def dietary_conflict(text, vegetarian, vegan):
    tokens = _catalog_tokens(text)
    return bool((vegetarian and tokens & ANIMAL) or (vegan and tokens & DAIRY))


ANIMAL = _excluded_terms([*_MEAT, "egg", "anchovies", "poultry", "gelatine", "shellfish"])
DAIRY = _excluded_terms([*_DAIRY, "honey", "buttermilk", "dahi", "makkhan"])
MISSING = {"", "unknown", "n/a", "unlisted", "unspecified", "unknown ingredients"}


def required_supported(text, required):
    tokens = _catalog_tokens(text)
    for term in required:
        if " " in term:
            # Keep compound identities intact, including plant milks. The
            # separator between two catalog entries is never a word break here.
            phrase = r"[-\s]+".join(re.escape(word) for word in term.split())
            if not re.search(rf"\b{phrase}\b", text, re.I):
                return False
            continue
        if term == "seafood" and tokens & {"fish", "prawn", "prawns", "shrimp", "crab"}:
            continue
        if term in {"prawns", "shrimp"} and tokens & {"prawn", "prawns", "shrimp", "shrimps"}:
            continue
        if not tokens.intersection(_variants(term)):
            return False
    return True


def title_supported(name, intent):
    terms = intent.get("dish_terms")
    if terms and not set(terms).intersection(re.findall(r"[a-z]+", name.lower().replace("biriyani", "biryani"))):
        return False
    target = intent.get("target_dish") or ""
    return not target.endswith(" 65") or bool(re.search(
        rf"\b{re.escape(target.split()[0])}[ -]+65\b", name, re.I))


def preparation_supported(attrs, method):
    """Require coverage of all cooking stages, including any pre-fry."""
    if attrs.get("preparation_complete") is not True:
        return False
    if method == "no_deep_frying":
        return attrs.get("deep_fried") is False
    if method == "no_frying":
        return attrs.get("fried") is False and not attrs.get("deep_fried")
    return attrs.get(method) is True


def eligibility(dish, intent, *, vegetarian, vegan, blocked_terms, blocked_phrases, diagnostics):
    """Return a failure code or None. Demo eligibility is limited to supplied tags."""
    attrs = dish.attributes or {}
    metadata = attrs.get("dataset_metadata") or {}
    diet = str(metadata.get("diet", "")).casefold().replace("-", "_")
    if intent.get("non_vegetarian") and (vegetarian or dish.vegetarian is not False):
        return "diet_conflict"
    if intent.get("south_indian") and dish.cuisine not in {
        "Andhra", "Telangana", "Tamil", "Karnataka", "Kerala", "South Indian"
    }:
        return "cuisine"
    if intent.get("meal_type") and metadata and metadata.get("meal_type") != intent["meal_type"]:
        return "meal"
    if not title_supported(dish.name, intent):
        return "dish"
    if vegan and metadata and diet != "vegan":
        return "diet_unverified"
    if vegetarian and (not dish.vegetarian or diet in {"non_veg", "non_vegetarian", "egg", "eggetarian"}):
        return "diet_conflict"
    required = intent.get("required_ingredients", ())
    if blocked_terms or required or intent.get("non_vegetarian"):
        if not dish.ingredients or any(not isinstance(v, str) or v.strip().casefold() in MISSING
                                       for v in dish.ingredients):
            return "ingredients_unknown"
        demo = "demo" in (dish.source_label or "").casefold()
        if blocked_terms and (attrs.get("ingredients_complete") is False or
                              (not demo and attrs.get("ingredients_complete") is not True)):
            return "ingredients_incomplete"
        listed = " | ".join([dish.name, *dish.ingredients])
        text = listed + " | " + dish.description
        tokens = _catalog_tokens(text)
        proteins = _dish_proteins(dish, tokens)
        if dietary_conflict(text, vegetarian, vegan) or vegetarian and proteins & ANIMAL:
            return "diet_conflict"
        if blocked_terms.intersection(tokens | proteins) or any(_matches_term(dish, term) for term in blocked_phrases):
            return "ingredient_conflict"
        if not required_supported(listed, required):
            return "required_ingredient_unverified"
    for method in intent.get("preparation_restrictions", ()):
        if not preparation_supported(attrs, method):
            return "preparation_unverified"
    for feature, direction in intent.get("mandatory_attributes", {}).items():
        value = _numeric_attribute(dish, feature)
        if value is None or (value < 7 if direction == "high" else value > 3):
            return "attribute_unverified"
    price = dish.price_inr
    if diagnostics is not None and price is not None and price >= (intent.get("budget_min") or 0):
        diagnostics["floor"] = min(price, diagnostics.get("floor", price))
    if not price_allowed(intent, price):
        return "price_unknown" if price is None else "price_outside_budget"
    return None
