"""One validated intent for catalog, evidence, agent and retrieval consumers."""
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .budget import parse_bounds

NON_VEG = re.compile(r"\bnon[- ]?veg(?:etarian)?\b")
PROTEINS = (
    "chicken", "fish", "egg", "paneer", "tofu", "mutton", "beef", "pork",
    "shrimp", "prawns", "seafood", "chickpeas", "lentils", "mushrooms",
)
SUPPORTED_DIETARY_TERMS = ("vegetarian", "veggie", "veg", "vegan", "plant-based")
UNSUPPORTED_DIETARY_PATTERNS = (
    r"\b(?:allerg(?:y|ic|ies|ens?)|intoleran(?:ce|t)|celiac|coeliac)\b",
    r"\b(?:gluten|dairy|lactose|nuts?|peanuts?|tree nuts?|sesame|shellfish|soy|soya|eggs?|milk|wheat|fish)\s*[- ]?free\b",
    r"\b(?:halal|kosher)\b",
)
MEAT_PROTEINS = ("chicken", "fish", "mutton", "beef", "pork", "shrimp", "prawns", "seafood")


class FoodIntent(BaseModel):
    # Retain the public parser's diagnostic flags and existing client keys.
    model_config = ConfigDict(extra="allow")
    query: str
    target_text: str
    reference_dish: str | None
    target_dish: str | None
    required_ingredients: list[str]
    excluded_ingredients: list[str]
    dietary_requirements: list[str]
    preparation_restrictions: list[str]
    mandatory_attributes: dict[str, str]
    attribute_targets: dict[str, str]
    budget_min: int | None = Field(ge=1, le=100000)
    budget_max: int | None = Field(ge=1, le=100000)
    budget_max_inclusive: bool
    budget_min_inclusive: bool = True
    budget_target: int | None
    budget_scope: Literal["person", "dish", "group"]
    meal_type: str | None
    cuisine: str | None
    recommendation_mode: Literal["auto", "usual", "different", "surprise"]
    temporary_scope: Literal["request", "meal", "today"]
    follow_up_context: list[str]
    ambiguous: bool
    contradictions: list[str]
    unsupported_constraints: list[str]


def scope_of(text: str):
    if re.search(r"\btoday\b", text, re.I):
        return "today"
    if re.search(r"\b(?:for now|this meal|just this time|tonight)\b", text, re.I):
        return "meal"
    return "request"


def _target(text):
    reference = re.search(
        r"\b(?:i (?:love|like|enjoy)|my favou?rite is|something like)\s+"
        r"([^,.;!?]{1,80}?)(?:\s+but\b|,\s*(?:but\s+)?(?=(?:i want|make|give|suggest)))", text,
    )
    if reference:
        return reference[1].strip(), text[:reference.start()] + " " + text[reference.end():]
    alternative = re.search(
        r"\b(?:alternative|substitute|replacement)\s+(?:to|for)\s+(.+?)(?=,|\.|\b(?:under|without|with|below)\b|$)", text)
    if alternative:
        return alternative[1].strip(), text[:alternative.start()] + " " + text[alternative.end():]
    return None, text


def parse_intent(query: str, budget_max: int | None = None) -> dict[str, Any]:
    text = query.lower().replace("’", "'")
    reference, text = _target(text)
    text = re.sub(r"\b(?:remember that i dislike|never (?:recommend|suggest)|do not recommend|don't recommend)\s+", "avoid ", text)
    text = re.sub(r"\b(?:i want|give me|suggest)\s+(?:an?\s+)?(?=(?:vegan|vegetarian|veg)\b)", "", text)
    text = re.sub(r"\b(?:alternative|substitute|replacement)\b", " ", text)
    text = re.sub(r"\b(?:for this meal|just this time|today|for now)\b", " ", text)
    prep = []
    for label, pattern in (
        ("no_deep_frying", r"\b(?:no|avoid|without|not)\s+deep[- ]fr(?:y|ying|ied)\b"),
        ("no_frying", r"\b(?:no|avoid|without|not)\s+fr(?:y|ying|ied)\b"),
    ):
        text, found = re.subn(pattern, " ", text)
        if found:
            prep.append(label)
    for method in ("steamed", "baked", "grilled"):
        text, found = re.subn(rf"\b(?:(?:must be|only)\s+{method}|{method}\s+only)\b", " ", text)
        if found:
            prep.append(method)
    text = re.sub(r"\b(?:exclude|excluding|skip|hold the|remove)\b", "avoid", text)
    text = re.sub(r"\b([a-z]+)\s+(?:lekunda|vaddu)\b", r"without \1. ", text)
    bounds = parse_bounds(text, budget_max)
    text = bounds.cleaned
    target_text = text.strip()
    minimum, budget, budget_target = bounds.minimum, bounds.maximum, bounds.target
    invalid_budget = bounds.invalid
    text = re.sub(r"\bno (\w+) no\b", r"no \1 and no", text)
    text = re.sub(r",\s*(?:suggest|show|recommend)\b", ". ", text)
    text = re.sub(r"\b(?:no|avoid|without|never|not|don't want|do not want)\s+non[- ]?veg(?:etarian)?\b", "vegetarian", text)
    non_veg = bool(NON_VEG.search(text))
    text = NON_VEG.sub(" ", text)
    text = re.sub(r"\b([a-z]+)\s+nahi\s+chahiye\b", r"without \1. ", text)
    protein_aliases = {
        "chicken": ("chicken", "chickens"), "fish": ("fish",),
        "egg": ("egg", "eggs"), "paneer": ("paneer",), "tofu": ("tofu",),
        "mutton": ("mutton",), "beef": ("beef",), "pork": ("pork",),
        "shrimp": ("shrimp", "shrimps"), "prawns": ("prawn", "prawns"),
        "seafood": ("seafood",), "chickpeas": ("chickpea", "chickpeas"),
        "lentils": ("lentil", "lentils"), "mushrooms": ("mushroom", "mushrooms"),
    }
    alias_to_protein = {
        alias: protein for protein, aliases in protein_aliases.items() for alias in aliases
    }
    protein_terms = "|".join(
        re.escape(alias) for alias in sorted(alias_to_protein, key=len, reverse=True)
    )
    protein_pattern = re.compile(rf"\b(?:{protein_terms})\b")
    negator_pattern = re.compile(
        r"\b(?:i\s+)?(?:do not|don't|dont|not|no|avoid|without|never)\s+"
        r"(?:(?:want|like|eat|have)\s+)?(?:any\s+)?"
    )
    negative_spans = []
    excluded_proteins_set = set()
    for marker in negator_pattern.finditer(text):
        remainder = text[marker.end():]
        boundary = re.search(r"[.;!?]|\b(?:but|maybe|just|instead|only|with)\b", remainder)
        end = marker.end() + (boundary.start() if boundary else len(remainder))
        negative_spans.append((marker.start(), end))
        excluded_proteins_set.update(
            alias_to_protein[match.group(0)] for match in protein_pattern.finditer(text[marker.end():end])
        )
    negative_text = text
    for start, end in reversed(negative_spans):
        negative_text = negative_text[:start] + " " + negative_text[end:]
    if "seafood" in excluded_proteins_set:
        excluded_proteins_set.update({"fish", "prawns", "shrimp", "crab", "salmon", "tuna", "anchovy"})
    excluded_proteins = sorted(excluded_proteins_set)
    protein = next(
        (
            alias_to_protein[alias]
            for alias in sorted(alias_to_protein, key=len, reverse=True)
            if re.search(rf"\b{re.escape(alias)}\b", negative_text)
        ),
        None,
    )
    no_meat = bool(re.search(
        r"\b(?:no|without|avoid|don't want|do not want)\b[^,.;!?]{0,40}\bmeat\b",
        text,
    ))
    if no_meat:
        excluded_proteins = sorted(set(excluded_proteins) | set(MEAT_PROTEINS))
    avoid: list[str] = []
    avoid_pattern = re.compile(
        r"\b(?:i\s+)?(?:do\s+not|don't|dont|not|no|avoid|without|never)\s+"
        r"(?:want\s+|like\s+|eat\s+|have\s+)?(?:any\s+)?(?:the\s+)?([a-z][a-z ,&-]+)"
        r"|\b(?:bored of|tired of|sick of|done with)\s+([a-z][a-z ,&-]+)"
    )
    excluded_phrases = {
        "spicy", "spice", "hot", "mild", "crispy", "crunchy", "filling",
        "something", "food", "anything", "too spicy", "oily", "sweet",
        "sour", "smoky", "smoke", "rich", "creamy", "light", "teekha", "halka",
        "healthy", "flavorful", "flavourful", "menu", "menu details",
    }
    for match in avoid_pattern.finditer(text):
        raw_phrase = match.group(1) or match.group(2) or ""
        clause = re.split(r"\b(?:under|below|up to|around|with|but|for|less|too|today|please|maybe|just|instead|only)\b", raw_phrase)[0]
        for part in re.split(r"[,&]|\b(?:and|or)\b", clause):
            phrase = re.sub(r"^(?:no|avoid|without|any)\s+", "", part.strip())
            if phrase and phrase not in excluded_phrases and phrase not in excluded_proteins:
                avoid.append(phrase)
    # A comma-separated follow-up can revise a soft spice preference.
    spice_text = next((part for part in reversed(text.split(",")) if re.search(
        r"\b(?:spicy|spice|hot|chilli|chili|teekha|mild)\b", part)), text)
    positive_spice_text = re.sub(r"\b(?:less|not|not too|nothing too|no|avoid) spicy\b", "", spice_text)
    spice_high = bool(re.search(r"\b(?:spicy|extra spicy|very spicy|hot|chilli|chili|teekha)\b", positive_spice_text))
    spice_low = bool(re.search(r"\b(?:mild|less spicy|not spicy|not too spicy|nothing too spicy|no spicy|no spice|avoid spicy|avoid spice)\b", spice_text))
    spice = "low" if spice_low else "high" if spice_high else None
    attribute_targets: dict[str, str] = {}
    attribute_patterns = {
        "sweet": (r"\b(?:sweet|sugary)\b", r"\b(?:not sweet|less sweet|not too sweet|no sweetness|nothing too sweet|too sweet)\b"),
        "sour": (r"\b(?:sour|tangy)\b", r"\b(?:not sour|less sour|not too sour)\b"),
        "smokiness": (r"\b(?:smoky|smokiness)\b", r"\b(?:not smoky|less smoky)\b"),
        "richness": (r"\b(?:rich|creamy|creaminess)\b", r"\b(?:not rich|less rich|not creamy)\b"),
        "oiliness": (r"\b(?:oily|oiliness)\b", r"\b(?:not oily|oily nahi|less oily|not too oily|low oil|light|halka|healthy)\b"),
    }
    for attribute, (high_pattern, low_pattern) in attribute_patterns.items():
        if re.search(low_pattern, text):
            attribute_targets[attribute] = "low"
        elif re.search(high_pattern, text):
            attribute_targets[attribute] = "high"
    if spice:
        attribute_targets["spice"] = spice
    if re.search(r"\b(?:crispy|crunchy|crisp)\b", text):
        attribute_targets["crunch"] = "high"
    if re.search(r"\b(?:filling|hearty|substantial|big portion|hungry|pet bharne wala)\b", text):
        attribute_targets["portion_size"] = "high"
    unsupported = sorted({
        match.group(0).strip()
        for pattern in UNSUPPORTED_DIETARY_PATTERNS
        for match in re.finditer(pattern, text)
    })
    if bounds.scope == "group" and (budget or budget_target):
        unsupported.append("group budget")
    high_protein_unsupported = bool(re.search(r"\b(?:high[- ]protein|protein[- ]rich)\b", text))
    if high_protein_unsupported:
        unsupported.append("high protein")
    vegan = bool(re.search(r"\b(?:vegan|plant-based)\b", text))
    vegetarian = vegan or bool(re.search(r"\b(?:vegetarian|veggie|veg)\b", text))
    filling = "portion_size" in attribute_targets
    adventure = bool(re.search(r"\b(?:adventurous|surprise|different|new|never tried|outside my usual|outside my usual choices)\b", text))
    if re.search(r"\b(?:usual|usually|normally|what i like|what i enjoy)\b", text):
        recommendation_mode = "usual"
    elif re.search(r"\b(?:different|something new|outside my usual)\b", text):
        recommendation_mode = "different"
    elif re.search(r"\b(?:surprise|never tried|adventurous)\b", text):
        recommendation_mode = "surprise"
    else:
        recommendation_mode = "auto"
    affordable = bool(re.search(r"\b(?:cheap|cheaper|affordable|budget[- ]friendly|low[- ]cost)\b", text))
    value_requested = bool(re.search(r"\b(?:good value|value for money|best value|great value)\b", text))
    unavailable_signals = []
    if value_requested:
        unavailable_signals.append("value for money (no quality or verified price-comparison data)")
    if re.search(r"\b(?:flavorful|flavourful|full of flavor|full of flavour)\b", text):
        unavailable_signals.append("flavor intensity")
    if re.search(r"\b(?:soggy|sogginess)\b", text):
        unavailable_signals.append("sogginess")
    if high_protein_unsupported:
        unavailable_signals.append("protein quantity")
    positive_protein = protein
    contradictions = ["budget"] if invalid_budget else []
    if non_veg and (vegetarian or no_meat):
        contradictions.append("diet")
    if spice_high and spice_low:
        contradictions.append("spice")
    if vegan and positive_protein == "paneer":
        contradictions.append("protein")
    if vegetarian and positive_protein in (*MEAT_PROTEINS, "egg"):
        contradictions.append("protein")
    if positive_protein and positive_protein in excluded_proteins:
        contradictions.append("protein")
    if any(re.search(rf"\b{re.escape(item)}\b", negative_text) for item in excluded_proteins):
        contradictions.append("protein")
    restaurant_discovery = bool(re.search(r"\b(?:restaurant|restaurants|place to eat|places to eat)\b", text))
    location_requested = bool(re.search(r"\b(?:near me|nearby|around here|close to me|in my area)\b", text))
    understood = bool(
        prep or non_veg or protein or excluded_proteins or spice or attribute_targets or vegetarian or budget is not None
        or budget_target is not None or avoid or adventure or affordable or value_requested
        or unsupported or location_requested
    )
    ambiguous = not understood and bool(text.strip())
    required = {alias_to_protein[a] for a in protein_pattern.findall(negative_text)}
    required.update(re.findall(r"\b(?:with|must contain|must include)\s+(?:some\s+)?(onion|garlic|rice|milk|peanuts?|cheese|butter|ghee)\b", negative_text))
    if re.search(r"\b(?:or|either)\b", negative_text) and len(required) > 1:
        unsupported.append("ambiguous ingredient alternatives")
    if required.intersection(avoid) or vegetarian and required.intersection((*MEAT_PROTEINS, "egg")):
        contradictions.append("ingredient")
    mandatory = {}
    if re.search(r"\b(?:must be|must stay|only)\s+(?:crispy|crunchy)\b", text):
        mandatory["crunch"] = "high"
    if re.search(r"\bmust be (?:mild|spicy)\b", text):
        mandatory["spice"] = spice or "low"
    diet = "vegan" if vegan else "vegetarian" if vegetarian else "non-vegetarian" if non_veg else None
    data = {
        "query": query,
        "target_text": target_text,
        "reference_dish": reference,
        "required_ingredients": sorted(required),
        "excluded_ingredients": sorted(set(avoid) | set(excluded_proteins)),
        "dietary_requirements": [diet] if diet else [],
        "preparation_restrictions": prep,
        "mandatory_attributes": mandatory,
        "budget_max_inclusive": bounds.inclusive,
        "budget_scope": bounds.scope,
        "temporary_scope": scope_of(query),
        "follow_up_context": [part.strip() for part in re.split(r",\s+(?!\d)", query)[1:]],
        "cuisine": "South Indian" if re.search(r"\bsouth indian\b", negative_text) else None,
        "south_indian": bool(re.search(r"\bsouth indian\b", negative_text)),
        "meal_type": "main_course" if re.search(r"\b(?:lunch|dinner)\b", negative_text)
        else next((m for m in ("breakfast", "snack", "dessert", "beverage")
                   if re.search(rf"\b{m}s?\b", negative_text)), None),
        "dish_terms": sorted(set(re.findall(
            r"\b(?:biryani|dosa|idli|pesarattu|paratha|pizza|burger|samosa|pulao|noodles|pasta|vada|upma|poha|uttapam|kheer|rasam|khichdi|roti|naan|tikka|pongal)\b",
            negative_text.replace("biriyani", "biryani").replace("idly", "idli").replace("dosai", "dosa"),
        ))),
        "protein": protein,
        "exclude_proteins": excluded_proteins,
        "spice_level": spice,
        "crunchy": bool(re.search(r"\b(?:crispy|crunchy)\b", text)),
        "filling": filling,
        "healthy": bool(re.search(r"\b(?:healthy|light|low oil)\b", text)),
        "vegetarian": vegetarian,
        "non_vegetarian": non_veg,
        "budget_min": minimum,
        "vegan": vegan,
        "budget_max": budget,
        "budget_target": budget_target,
        "avoid": sorted(set(avoid)),
        "attribute_targets": attribute_targets,
        "unsupported_constraints": sorted(set(unsupported)),
        "unavailable_signals": unavailable_signals,
        "contradictions": sorted(set(contradictions)),
        "affordable": affordable,
        "value_requested": value_requested,
        "adventure_level": "high" if adventure else "medium",
        "recommendation_mode": recommendation_mode,
        "ambiguous": ambiguous,
        "restaurant_discovery": restaurant_discovery,
        "location_requested": location_requested,
    }
    numbered = re.search(r"\b(chicken|paneer|gobi|mushroom|fish|prawn)[ -]+65\b", negative_text)
    data["target_dish"] = numbered[1] + " 65" if numbered else " ".join(data["dish_terms"]) or None
    return FoodIntent.model_validate(data).model_dump()
