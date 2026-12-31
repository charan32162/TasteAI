"""Version 1 contracts for shareable recipe-level knowledge."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Keys = Annotated[tuple[Key, ...], Field(min_length=1)]
Dimension = Literal["chilli_heat", "sweetness", "tanginess", "saltiness", "exterior_crispiness",
                "softness", "oiliness", "crunchiness", "richness"]
Band = Literal["unknown", "absent", "not_applicable", "neutral", "low", "moderate",
               "high", "very_high", "conflicting"]
Method = Literal["soaked", "blanched", "marinated", "fermented", "deep_fried", "pan_fried",
                 "tempered", "baked", "griddled", "steamed", "grilled", "boiled", "sauteed",
                 "oiled_mould", "ground", "pan_cooked", "roasted", "leavened",
                 "fried_garnish", "water_soaked", "yogurt_dressed", "pressure_cooked", "reduced",
                 "parboiled", "simmered", "fried_unspecified", "layered", "dum_cooked", "rested"]
Diet = Literal["vegetarian", "vegan", "non_vegetarian", "unknown", "conflicting"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Source(Record):
    id: Key
    credit: Text
    url: Annotated[str, StringConstraints(pattern=r"^https://[a-zA-Z0-9.-]+\.[a-z]+/\S+$")]
    accessed: date
    revision: Text
    rights: Literal["link_and_original_facts"]
    purpose: Literal["recipe", "component", "terminology", "sensory_assessment"]
    applies_to: Keys  # Stable preparation IDs or dictionary subjects, never a global citation.


class Alias(Record):
    language: Literal["en", "te", "te-Latn"]
    value: Text
    source: Key
    kind: Literal["attested", "transliteration"]


class Named(Record):
    id: Key
    name: Text


class Identity(Named):
    aliases: tuple[Alias, ...] = ()


class DishIdentity(Identity):
    family: Key
    source: Key
    association: Text | None = None


class Ingredient(Identity):
    policy: Literal["plant", "mineral", "meat", "egg", "dairy", "other_animal",
                    "compound", "category", "unresolved"]
    includes: tuple[Key, ...] = ()  # Actual constituents, e.g. rice flour contains rice.
    categories: tuple[Key, ...] = ()  # A specific oil belongs to a category without adding another oil.


class Component(Record):
    role: Literal["base", "oil", "coating", "batter", "filling", "seasoning", "garnish",
                  "paste", "side", "marinade", "tempering", "gravy", "onion_fry", "egg_fry", "finish"]
    items: Keys
    state: Literal["present", "absent", "unknown", "conflicting", "omitted"]
    source: Key
    locator: Text
    kind: Literal["source_fact", "curated"]


class SensoryClaim(Record):
    dimension: Dimension
    part: Literal["whole", "surface", "interior", "filling"]
    # A published description supports a trait, not a calibrated intensity.
    band: Band = "unknown"
    kind: Literal["description", "assessment"]
    sources: Keys
    locator: Text
    review: Literal["pending", "accepted", "disputed"] = "pending"
    decision: Text | None = None

    @model_validator(mode="after")
    def validate_support(self):
        if self.kind == "description" and self.band != "unknown":
            raise ValueError("description cannot supply a measured band")
        if self.review == "accepted" and (not self.decision or
                                         self.kind == "assessment" and self.band == "unknown"):
            raise ValueError("accepted sensory claim needs a review reference")
        if self.band == "not_applicable" and not self.decision:
            raise ValueError("not applicable needs a reason")
        if self.band == "conflicting" and (len(set(self.sources)) < 2 or self.review != "disputed"):
            raise ValueError("conflicting evidence needs separate sources and dispute status")
        if self.dimension == "exterior_crispiness" and self.part != "surface":
            raise ValueError("crispiness needs surface evidence")
        return self


class Price(Record):
    kind: Literal["unknown", "synthetic", "estimated", "user_provided", "observed"]
    inr: Annotated[int, Field(gt=0)] | None = None
    unit: Text | None = None
    location: Text | None = None
    observed_on: date | None = None
    valid_until: date | None = None
    source: Key | None = None

    @model_validator(mode="after")
    def validate_price(self):
        if self.kind == "unknown":
            if any(value is not None for key, value in self if key != "kind"):
                raise ValueError("unknown price must be empty")
        elif not (self.inr and self.unit and self.source):
            raise ValueError("price needs amount, unit and evidence")
        if self.kind == "observed" and not (self.location and self.observed_on and self.valid_until):
            raise ValueError("observation needs place and validity interval")
        if self.valid_until and (not self.observed_on or self.valid_until < self.observed_on):
            raise ValueError("invalid price interval")
        return self

    def current(self, *, location: str, unit: str, on: date) -> int | None:
        if (self.kind == "observed" and self.location == location and self.unit == unit
                and self.observed_on <= on <= self.valid_until):
            return self.inr
        return None


class Preparation(Identity):
    revision: Annotated[int, Field(ge=1)]
    dish: Key
    form: Literal["dry", "coated", "plain", "filled", "layered"]
    scope: Text
    serving: Literal["fresh_without_sides", "fresh_with_sides"]
    meal: Literal["breakfast", "snack", "main_course"]
    source: Key
    method_locator: Text
    methods: Annotated[tuple[Method, ...], Field(min_length=1)]
    methods_complete: bool
    components: Annotated[tuple[Component, ...], Field(min_length=1)]
    coverage: Literal["complete", "partial", "unknown"]
    diet: Diet
    sensory: tuple[SensoryClaim, ...]
    price: Price
    review: Literal["pending", "accepted", "disputed"]
    decision: Text | None = None


class IngredientAliases(Record):
    """A later vocabulary can name an inherited ingredient without rewriting it."""
    id: Key
    aliases: Annotated[tuple[Alias, ...], Field(min_length=1)]


class DishQuery(Alias):
    """A search term can cover several dishes without merging their identities."""
    kind: Literal["attested", "transliteration", "qualified"]
    dishes: Keys
    extends: Key | None = None


class Manifest(Record):
    schema_version: Literal["1.0", "1.1", "1.2", "1.3", "1.4"]
    release: Annotated[str, StringConstraints(pattern=r"^1\.\d+\.\d+$")]
    parent: Text | None
    rubric: Literal["sensory_v1"]
    normalization: Literal["nfc_v1"]
    scope: Literal["reference_recipes"]
    families: tuple[Named, ...]
    dishes: tuple[DishIdentity, ...]
    sources: tuple[Source, ...]
    ingredient_aliases: tuple[IngredientAliases, ...] = ()
    dish_queries: tuple[DishQuery, ...] = ()
    ingredient_count: Annotated[int, Field(gt=0)]
    preparation_count: Annotated[int, Field(gt=0)]
    ingredients_sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    preparations_sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
