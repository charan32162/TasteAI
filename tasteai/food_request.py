"""One validated intent for catalog, evidence, agent and retrieval consumers."""
import re
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .budget import parse_bounds

if TYPE_CHECKING:
    from .knowledge import Catalog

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


# A price is already validated and retained in Budget when this marker is
# encountered. Keep its position so it can also terminate a reference name.
_PRICE = "\x00"
_REFERENCE = re.compile(
    r"\b(?:(?P<preference>i (?:really )?(?:love|like|enjoy)|my favou?rite(?: dish)? is)"
    r"|(?:alternative|substitute|replacement) (?:to|for)"
    r"|(?:alternative|version) of|something (?:similar to|like)|similar to|instead of)\s+"
)
_AVERSION = r"(?:(?:i am|i'm) )?(?:bored of|tired of|sick of|done with)"
# Scan for the next instruction instead of consuming the remainder of the
# request. Keep conjunctions inside names such as 'Fish and Chips'.
_INSTRUCTION = re.compile(
    r"[\x00,.;:!?—–\n]|\s+-\s+|\b(?:but|however|instead|though|yet|now|please|then|"
    rf"{_AVERSION}|"
    r"(?:can|could|would) you|i (?:want|need|prefer|would like)|i'd like|give|suggest|find|show|"
    r"recommend|make|keep|retain|preserve|switch|something|must|only|with|without|except|"
    r"no|not|never|avoid|exclude|excluding|skip|hold|remove|don't|do not|"
    r"(?:non[- ]?)?veg(?:etarian)?|vegan|plant[- ]based|eggless|"
    r"under|below|less than|up to|within|max(?:imum)?|between|budget|around|"
    r"per (?:dish|person)|for (?:the|this|today)|today|[a-z]+-free|"
    r"allerg(?:y|ies|ic|ens?)|gluten free|dairy free|lactose free|halal|kosher|"
    r"[a-z]+ (?:lekunda|vaddu|nahi chahiye)|(?:steamed|grilled|baked) only)\b"
)


def _target(text: str) -> tuple[str | None, str]:
    marker = _REFERENCE.search(text)
    if not marker:
        return None, text
    rest = text[marker.end():]
    if re.match(r"(?:what i|my usual|my normal|i usually)\b", rest):
        return None, text
    # Allow a dietary adjective at the start of a real dish name.
    leading = re.match(r"(?:non[- ]?)?veg(?:etarian)?\s+|vegan\s+", rest)
    boundary = _INSTRUCTION.search(rest, leading.end() if leading else 0)
    end = boundary.start() if boundary else len(rest)
    suffix = rest[end:]
    if marker["preference"] and not suffix.strip(" ,.;:!?\n"):
        return None, text
    name = re.sub(r"\s+(?:and|for|that's|that is|which is|that's also)$", "", rest[:end].strip())
    name = name.strip(" \"'“”")
    if not name:
        return None, text
    return name, text[:marker.start()] + " " + suffix


def _incomplete_instruction(text: str) -> bool:
    """Abstain when a bound or an instruction is missing its operand."""
    return bool(re.search(
        r"\b(?:under|below|less than|up to|within|maximum|between)\b|"
        r"\b(?:avoid|without|no|must|must be|must contain|must include|except|with)"
        r"\s*(?=$|[,.;!?\x00])", text))


@lru_cache(maxsize=1)
def _default_catalog():
    # Defer the import until eligibility and the parser have both initialized.
    # Only the immutable pilot is cached. Explicit snapshots are request-local.
    from .knowledge import load

    return load()


def _ingredient(term, proteins, catalog):
    from .knowledge import normalize

    name = normalize(term)
    if name in proteins:
        return proteins[name]
    if name in {"butter", "cheese"}:  # Existing demo terms outside the pilot.
        return name
    if catalog is None:
        catalog = _default_catalog()
    key = catalog.ingredient(name)
    if key:
        return catalog.ingredients[key].name
    if name == "potatoes":
        return "potato"
    return None


# Consume aversions as a unit so they end the preceding list and their
# internal "with" cannot start a second, positive ingredient requirement.
_REQUIREMENT = re.compile(
    rf"\b(?:(?P<aversion>{_AVERSION})|must(?:\s+(?:include|contain|have|be|stay))?|with|only)\b"
)
_END_REQUIREMENT = re.compile(
    r"[\x00.;!?—–]|\b(?:without|avoid|no|not|never|don't|do not|but|please|"
    r"keep|retain|preserve|instead|for|suggest|give|show)\b"
)
_SEPARATOR = re.compile(r"\s*(?:,\s*(?:and\b)?|&|\band\b|\bplus\b)\s*")
_DIET_OR_CUISINE = {*SUPPORTED_DIETARY_TERMS, "non-veg", "non-vegetarian", "south indian"}
_METHODS = {"steamed": "steamed", "grilled": "grilled", "baked": "baked",
            "non-fried": "no_frying", "non fried": "no_frying"}
_REGIONAL_METHODS = {"tempered": "tempered", "filled": "filled", "leavened": "leavened",
                     "deep fried": "deep_fried", "fried": "fried"}
_DUM_METHODS = {"dum cooked": "dum_cooked", "marinated": "marinated", "boiled": "boiled",
                "parboiled": "parboiled", "roasted": "roasted"}
_MARINATION = {"marination", "marinated", "marinating", "marinade"}
_NEGATED_STAGE = re.compile(r"\b(?:non[- ‐‑]?|un)(fermented|tempered|filled|leavened)\b")
_STAGE_MEDIUM = re.compile(
    r"\b(?:(?:tempered|tempering) (?:in|using|with)|for (?:the )?tempering|"
    r"(?:oil|ghee|butter) (?:tempered|tempering)|(?:in|using) (?:\w+ ){0,2}(?:oil|ghee|butter))\b"
)
_TRAITS = {"crispy": ("crunch", "high"), "crunchy": ("crunch", "high"),
           "spicy": ("spice", "high"), "mild": ("spice", "low"), "soft": ("softness", "high")}


def _requirements(text, proteins, catalog):
    """Consume each coordinated operand up to the next instruction or price."""
    required, methods, attributes, unsupported = set(), set(), {}, set()
    version = catalog.manifest.schema_version if catalog is not None else None
    compounds = set()
    markers = list(_REQUIREMENT.finditer(text))
    for index, marker in enumerate(markers):
        if marker["aversion"]:
            continue
        cue = marker.group()
        stop = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        end = _END_REQUIREMENT.search(text, marker.end(), stop)
        clause = text[marker.end():end.start() if end else stop].strip()
        follows = end.group() not in ".;!?" if end else stop < len(text)
        if follows:
            clause = re.sub(r"(?:,\s*)?(?:\band|[,&])$", "", clause).strip()
        if cue == "only" and not clause:
            # A trailing modifier can qualify a diet or protein already
            # handled by its own pass. A bare or unknown "only" still fails.
            previous = re.search(r"\b([\w-]+)\s*$", text[:marker.start()])
            if previous and (previous[1] in proteins or previous[1] in _DIET_OR_CUISINE):
                continue
        ingredients = cue in {"with", "must include", "must contain", "must have"}
        if cue == "with" and clause in {"something new", "something different"}:
            continue
        if cue == "must":
            unsupported.add("incomplete restriction")
            continue
        for index_in_list, part in enumerate(_SEPARATOR.split(clause)):
            if version in {"1.3", "1.4"} and (not ingredients or cue == "with") and _NEGATED_STAGE.fullmatch(part):
                # The standalone stage pass consumes these before positive matching.
                continue
            if cue == "with" and _METHODS.get(part) == "no_frying":
                # The standalone method pass owns this coordinated modifier.
                continue
            if part in _DIET_OR_CUISINE and (not ingredients or index_in_list):
                # These constraints have dedicated fields in FoodIntent.
                continue
            if cue == "only":
                # Let the protein pass handle the noun, but still check
                # any modifier in phrases such as "only grilled chicken".
                if part in proteins:
                    continue
                modifier, _, noun = part.partition(" ")
                if noun in proteins:
                    part = modifier
            if cue == "with" and version in {"1.3", "1.4"} and part == "filling":
                methods.add("filled")
            elif ingredients:
                term = _ingredient(re.sub(r"^(?:some|an?|the)\s+", "", part), proteins, catalog)
                if term:
                    required.add(term)
                    if catalog is not None and " " in term:
                        compounds.add(part)
                else:
                    unsupported.add("unverified required ingredient")
            elif part == "fermented" and version in {"1.2", "1.3", "1.4"}:
                methods.add(part)
            elif version in {"1.3", "1.4"} and part.replace("-", " ") in _REGIONAL_METHODS:
                methods.add(_REGIONAL_METHODS[part.replace("-", " ")])
            elif version == "1.4" and part.replace("-", " ") in _DUM_METHODS:
                methods.add(_DUM_METHODS[part.replace("-", " ")])
            elif part in _METHODS:
                methods.add(_METHODS[part])
            elif part in _TRAITS:
                feature, direction = _TRAITS[part]
                if feature in attributes and attributes[feature] != direction:
                    unsupported.add("unverified required attribute")
                attributes[feature] = direction
            else:
                # Never accept a recognized prefix while dropping an unknown tail.
                unsupported.add("unverified required attribute")
    return required, methods, attributes, unsupported, compounds


_DISH_TERM = re.compile(
    r"\b(?:biryani|dosa|idli|pesarattu|paratha|pizza|burger|samosa|pulao|noodles|pasta|vada|upma|poha|uttapam|kheer|rasam|khichdi|roti|naan|tikka|pongal)\b"
)
_FRYING = re.compile(r"(?P<deep>deep[- ])?fr(?:y|ying|ied)")
_NEGATIVE_STAGES = {"tempering": "no_tempering", "tempered": "no_tempering",
                    "filling": "no_filling", "filled": "no_filling",
                    "fermentation": "no_fermentation", "fermented": "no_fermentation"}


def _dish_suffix(clause, catalog):
    """Split a leading exclusion only between a known ingredient and dish."""
    from .knowledge import normalize

    for gap in re.finditer(r",\s*|\s+", clause):
        tail = normalize(clause[gap.end():])
        if not (_DISH_TERM.fullmatch(tail.removeprefix("plain ")) or
                tail in catalog.dish_names or tail in catalog.preparation_names or
                tail in catalog.dish_queries or
                (catalog.manifest.schema_version in {"1.2", "1.3", "1.4"} and
                 tail.removeprefix("plain ") in catalog.dish_names)):
            continue
        if catalog.ingredient(tail):
            # A dual-use name such as poha can still belong to the list.
            continue
        last = re.split(r"[,&]|\b(?:and|or)\b", clause[:gap.start()])[-1]
        if (catalog.ingredient(last) or _FRYING.fullmatch(last.strip()) or
                (catalog.manifest.schema_version in {"1.3", "1.4"} and last.strip() in _NEGATIVE_STAGES) or
                (catalog.manifest.schema_version == "1.4" and last.strip() in _MARINATION)):
            return gap.start()
    return len(clause)


def split_exclusions(text, catalog):
    """Return negative operands and the remaining text for positive name matching."""
    negator_pattern = re.compile(
        r"\b(?:i\s+)?(?:do not|don't|dont|not|no|avoid|without|never|"
        rf"(?P<aversion>{_AVERSION}))\s+"
        r"(?:(?:want|like|eat|have)\s+)?(?:any\s+)?(?:the\s+)?"
    )
    markers = list(negator_pattern.finditer(text))
    clauses = []
    positive_parts = []
    cursor = 0
    for index, marker in enumerate(markers):
        stop = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        boundary = re.search(
            r"[.;:!?—–]|\b(?:but|maybe|just|instead|only|with|must|keep|retain|preserve|"
            r"vegetarian|vegan|veg|plant-based|please|for|less|today|make|suggest|give|show)\b",
            text[marker.end():stop],
        )
        end = marker.end() + boundary.start() if boundary else stop
        clause = text[marker.end():end]
        vocabulary = _default_catalog() if catalog is None else catalog
        end = marker.end() + _dish_suffix(clause, vocabulary)
        clauses.append((text[marker.end():end], bool(marker["aversion"])))
        positive_parts.append(text[cursor:marker.start()])
        cursor = end
    return clauses, " ".join([*positive_parts, text[cursor:]])


def parse_intent(query: str, budget_max: int | None = None, *,
                 catalog: "Catalog | None" = None) -> dict[str, Any]:
    """Use the pilot unless an offline caller supplies its own validated catalog."""
    text = query.lower().replace("’", "'").replace(_PRICE, " ")
    text = re.sub(r"\s+", " ", re.sub(r"[()]", ", ", text)).strip()
    bounds = parse_bounds(text, budget_max, marker=" " + _PRICE + " ")
    text = re.sub(r"\bfor\s+(?=\x00)", "", bounds.cleaned)
    reference, text = _target(text)
    if reference:
        text = re.sub(r"\b(?:(?:can|could|would) you|now|please|then|instead|however)\b", " ", text)
        text = re.sub(r"^[-—–,.;:!?\s]+", "", text)
    text = re.sub(r"\b(?:crispiness|crunchiness|crispness)\b", "crispy", text)
    text = re.sub(r"\b(?:remember that i dislike|never (?:recommend|suggest)|do not recommend|don't recommend)\s+", "avoid ", text)
    text = re.sub(r"\b(?:i want|give me|suggest)\s+(?:an?\s+)?(?=(?:vegan|vegetarian|veg)\b)", "", text)
    text = re.sub(r"\b(?:alternative|substitute|replacement)\b", " ", text)
    text = re.sub(r"\b(?:for this meal|just this time|today|for now)\b", " ", text)
    text = re.sub(r"\b(?:exclude|excluding|except(?: for)?|skip|hold the|remove)\b", "avoid", text)
    text = re.sub(r"\b(paneer|garlic|onion)(?:\s+|\s*[-‐‑]\s*)free\b", r"without \1", text)
    batch_three = catalog is not None and catalog.manifest.schema_version in {"1.3", "1.4"}
    batch_four = catalog is not None and catalog.manifest.schema_version == "1.4"
    if batch_four:
        text = re.sub(r"\bbiriyani\b", "biryani", text)
        text = re.sub(r"\bwhile (?:preserving|keeping|retaining)\b", "keep", text)
        text = re.sub(r"\begg(?:[- ‐‑]free|less)\b", "without egg", text)
        text = re.sub(r"\b(?:non[- ]?|un)marinated\b", "without marination", text)
        text = re.sub(r"\b(fried|roasted)[-‐‑](onions?|cumin)\b", r"\1 \2", text)
    if batch_three:
        text = re.sub(r"\b(tempering|filling|fermentation|leavening)[- ‐‑]free\b", r"without \1", text)
    text = re.sub(r"\bnon\s*[-‐‑]\s*fried\b", "non-fried", text)
    text = re.sub(r"\b([a-z]+)\s+(?:lekunda|vaddu)\b", r"without \1. ", text)
    text = re.sub(r"\b([a-z]+)\s+nahi\s+chahiye\b", r"without \1. ", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\bmust not (?:contain|include|have)\b", "without", text)
    text = re.sub(r"\b(?:must not be|must be not) (?=(?:deep[- ])?fried\b)", "not ", text)
    text = re.sub(r"\b(?:must be )?(steamed|baked|grilled) only\b", r"only \1", text)
    text = re.sub(r"\bbut also\b", "and", text)
    # A negative clause or a parsed price owns this connector. Keep the
    # price marker as a boundary and leave incomplete budgets unsupported.
    text = re.sub(r"\bwith (?=(?:no|without)\s)", "", text)
    text = re.sub(r"\bwith (?:a )?(?:budget (?:of )?)?(?=\x00)", "", text)
    incomplete = _incomplete_instruction(text)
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
    required, methods, mandatory, unsupported_terms, compounds = _requirements(text, alias_to_protein, catalog)
    regional = catalog is not None and catalog.manifest.schema_version in {"1.2", "1.3", "1.4"}
    # An explicit similarity request cannot be answered by filtering on
    # exclusions alone. Do not consult an offline vocabulary in live search.
    if reference and (batch_three or re.search(r"\bsimilar\s+to\b", query, re.I)):
        unsupported_terms.add("reference comparison unavailable")
    if regional:
        # These stage claims are available only in explicit offline inspection.
        if batch_three:
            for stage in _NEGATED_STAGE.findall(text):
                if stage == "leavened":
                    # A missing chemical leavener does not rule out natural leavening.
                    unsupported_terms.add("unverified negative method")
                else:
                    methods.add(_NEGATIVE_STAGES[stage])
            text = _NEGATED_STAGE.sub(" ", text)
            if re.search(r"\b(?:non[- ]?|un|not |no |without |avoid )steam(?:ed|ing)\b", text):
                unsupported_terms.add("unverified negative method")
        elif re.search(r"\b(?:non[- ]?|un|not |no |without |avoid )(?:ferment(?:ed|ation)|steam(?:ed|ing))\b", text):
            unsupported_terms.add("unverified negative method")
        else:
            methods.update(re.findall(r"\b(?:steamed|fermented)\b", text))
        unknown_variant = (r"\b(?:instant|wheat|millet) idl[yi]\b|\bdahi (?:garelu|vada)\b" if batch_three else
                           r"\b(?:rava|instant|wheat|millet) idl[yi]\b|\b(?:perugu|dahi) (?:garelu|vada)\b")
        if re.search(unknown_variant, text.replace("-", " ")):
            unsupported_terms.add("unverified dish variant")
    # A standalone adjective is binding even outside a "must be" list.
    text, non_fried = re.subn(r"\bnon[- ]fried\b", " ", text)
    if non_fried:
        methods.add("no_frying")
    for label, pattern in (
        ("no_deep_frying", r"\b(?:no|avoid|without|not)\s+deep[- ]fr(?:y|ying|ied)\b"),
        ("no_frying", r"\b(?:no|avoid|without|not)\s+fr(?:y|ying|ied)\b"),
    ):
        # In offline inspection retain the compound "frying oil" for
        # exclusion checks as well as the conservative method restriction.
        if catalog is not None and label == "no_frying" and catalog.ingredient("frying oil"):
            pattern += r"(?![- ]oil\b)"
            if batch_four:
                pattern += r"(?! onions?\b)"
        # Keep a shared negator until the list is split, e.g. "no frying or oil".
        text, found = re.subn(pattern + r"(?!\s*(?:[,&]|(?:and|or)\b))", " ", text)
        if found:
            methods.add(label)
    text = re.sub(r"\s+", " ", text.replace(_PRICE, " "))
    target_text = text.strip()
    minimum, budget, budget_target = bounds.minimum, bounds.maximum, bounds.target
    invalid_budget = bounds.invalid
    text = re.sub(r",\s*(?:suggest|show|recommend)\b", ". ", text)
    text = re.sub(r"\b(?:no|avoid|without|never|not|don't want|do not want)\s+non[- ]?veg(?:etarian)?\b", "vegetarian", text)
    non_veg = bool(NON_VEG.search(text))
    text = NON_VEG.sub(" ", text)
    protein_terms = "|".join(
        re.escape(alias) for alias in sorted(alias_to_protein, key=len, reverse=True)
    )
    protein_pattern = re.compile(rf"\b(?:{protein_terms})\b")
    clauses, negative_text = split_exclusions(text, catalog)
    if regional:
        required.update(catalog.title_ingredients(negative_text, required, _DISH_TERM.findall(negative_text)))
        # Resolve cooking adjectives outside exclusions. A named ingredient
        # does not establish which stage used it (e.g. paste vs frying oil).
        positive = negative_text.replace("-", " ")
        if batch_three:
            methods.update(re.findall(r"\b(?:steamed|fermented|tempered|leavened|filled)\b", positive))
            if _STAGE_MEDIUM.search(positive):
                unsupported_terms.add("unverified cooking medium")
        if batch_four:
            # Ingredient modifiers belong to the compound, not the whole dish.
            positive = re.sub(r"\b(?:fried onions?|roasted cumin powder)\b", " ", positive)
            if re.search(r"\b(?:only boiled|boiled (?:eggs? )?only)\b", positive):
                unsupported_terms.add("unverified exclusive boiling")
            if re.search(r"\bbiryani\b", positive) and re.search(r"\b(?:pulao|pakki|kacchi|kachi)\b", positive):
                unsupported_terms.add("unverified dish variant")
            for stage, restriction in _DUM_METHODS.items():
                if re.search(rf"\b{stage}\b", positive):
                    methods.add(restriction)
            if re.search(r"\bdum (?:ka )?biryani\b", positive):
                methods.add("dum_cooked")
        for stage in re.findall(r"\b(?:grilled|baked|deep fried|pan fried|pan cooked|air ?fried|fried)\b", positive):
            if stage.startswith("air"):
                unsupported_terms.add("unverified cooking method")
            else:
                methods.add(stage.replace(" ", "_"))
        if re.search(r"\b(?:(?:fried|cooked) (?:in|using|with (?:\w+ ){0,2}oil)|for (?:deep )?frying)\b", positive):
            unsupported_terms.add("unverified cooking medium")
    excluded_proteins_set = {
        alias_to_protein[alias] for clause, _ in clauses for alias in protein_pattern.findall(clause)
    }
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
    excluded_phrases = {
        "spicy", "spice", "hot", "mild", "crispy", "crunchy", "filling",
        "something", "food", "anything", "too spicy", "oily", "sweet",
        "sour", "smoky", "smoke", "rich", "creamy", "light", "teekha", "halka",
        "healthy", "flavorful", "flavourful", "menu", "menu details",
    }
    for clause, aversion in clauses:
        for part in re.split(r"[,&]|\b(?:and|or)\b", clause):
            phrase = re.sub(r"^any\s+", "", part.strip())
            if batch_three and phrase in _NEGATIVE_STAGES:
                methods.add(_NEGATIVE_STAGES[phrase])
                continue
            if batch_four and phrase in _MARINATION:
                methods.add("no_marination")
                continue
            if frying := _FRYING.fullmatch(phrase):
                methods.add("no_deep_frying" if frying["deep"] else "no_frying")
                continue
            if catalog is not None and catalog.ingredient(phrase) == "frying_oil":
                methods.add("no_frying")
            quality = re.sub(r"^(?:anything |something )?too ", "", phrase)
            if phrase and quality not in excluded_phrases and (aversion or phrase not in alias_to_protein):
                vocabulary = _default_catalog() if catalog is None else catalog
                key = vocabulary.ingredient_names.get(phrase)
                avoid.append(vocabulary.ingredients[key].name if key else phrase)
    prep = sorted(methods)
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
    portion_text = re.sub(r"\b(?:upma[- ]|with )filling\b", "", negative_text) if batch_three else text
    if re.search(r"\b(?:filling|hearty|substantial|big portion|hungry|pet bharne wala)\b", portion_text):
        attribute_targets["portion_size"] = "high"
    unsupported = sorted(unsupported_terms | {
        match.group(0).strip()
        for pattern in UNSUPPORTED_DIETARY_PATTERNS
        for match in re.finditer(pattern, text)
    })
    if incomplete or (re.search(r"\b[a-z]+-free\b", text) and not unsupported):
        unsupported.append("incomplete restriction")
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
        required or mandatory or prep or non_veg or protein or excluded_proteins or spice or attribute_targets or vegetarian or budget is not None
        or budget_target is not None or avoid or adventure or affordable or value_requested
        or unsupported or location_requested
    )
    ambiguous = not understood and bool(text.strip())
    required.update(alias_to_protein[a] for a in protein_pattern.findall(negative_text))
    if re.search(r"\b(?:or|either)\b", negative_text) and len(required) > 1:
        unsupported.append("ambiguous ingredient alternatives")
    excluded = {_ingredient(term, alias_to_protein, catalog) or term for term in (*avoid, *excluded_proteins)}
    if required & excluded or vegetarian and required.intersection((*MEAT_PROTEINS, "egg")):
        contradictions.append("ingredient")
    if batch_three and any({stage, negative} <= methods for stage, negative in (
        ("fermented", "no_fermentation"), ("tempered", "no_tempering"), ("filled", "no_filling"),
        ("marinated", "no_marination")
    )):
        contradictions.append("preparation")
    diet = "vegan" if vegan else "vegetarian" if vegetarian else "non-vegetarian" if non_veg else None
    dish_text = negative_text
    # Use the resolved operand's original spelling, including hyphens and
    # plurals. An independent dish mention outside the compound remains.
    for phrase in compounds:
        dish_text = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", " ", dish_text)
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
        "dish_terms": sorted(set(_DISH_TERM.findall(
            dish_text.replace("biriyani", "biryani").replace("idly", "idli").replace("dosai", "dosa"),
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
    if regional and not numbered:
        names = catalog.title_mentions(negative_text, required)
        if len(names) == 1:
            name = next(iter(names))
            if not name.endswith(" 65"):
                # Keep the requested spelling without adding unrequested qualifiers.
                data["target_dish"] = name
                data["ambiguous"] = False
    return FoodIntent.model_validate(data).model_dump()
