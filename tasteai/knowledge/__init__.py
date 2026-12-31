"""Load one immutable reference snapshot. No database, demo rows or network access."""

import hashlib
import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Mapping, get_args

from ..eligibility import dietary_conflict
from ..food_request import MEAT_PROTEINS
from .schema import Dimension, Ingredient, Manifest, Preparation

PILOT = Path(__file__).with_name("pilot")
CANDIDATE = Path(__file__).with_name("candidate")
BATCH2 = Path(__file__).with_name("candidate_1_2")
BATCH3 = Path(__file__).with_name("candidate_1_3")
BATCH4 = Path(__file__).with_name("candidate_1_4")

# A source remains relevant to exclusions. A positive request for a distinct
# ingredient needs at least one path that does not pass through a derivative.
_DERIVATIVES = {
    "sesame": {"sesame_oil"}, "peanut": {"peanut_oil"},
    "milk": {"yogurt", "ghee", "paneer"},
    "rice": {"rice_flour", "rice_rava", "idli_rava", "poha"},
}


def normalize(text: str) -> str:
    """Preserve Telugu vowel signs and viramas, including when surrounded by punctuation."""
    text = unicodedata.normalize("NFC", text.casefold())
    chars = (c if unicodedata.category(c)[0] in "LMN" else " " for c in text)
    return " ".join("".join(chars).split())


def _unique(values, label):
    seen = set()
    for value in values:
        if not value or value in seen:
            raise ValueError(f"empty or duplicate {label}: {value}")
        seen.add(value)


def _object(pairs):
    _unique((k for k, _ in pairs), "JSON key")
    return dict(pairs)


def _parse(model, line, context):
    try:
        # Pydantic's JSON decoder otherwise silently accepts duplicate object keys.
        json.loads(line, object_pairs_hook=_object)
        return model.model_validate_json(line)
    except ValueError as exc:
        raise ValueError(f"{context}: {exc}") from exc


def _rows(layers, kind, model):
    """Check every cumulative fingerprint, including the packaged parents."""
    rows = []
    digest = hashlib.sha256()
    for folder, manifest in layers:
        path = folder / f"{kind}s.jsonl"
        content = path.read_text(encoding="utf-8")
        digest.update(content.encode())
        rows.extend(_parse(model, line, f"{path.name}:{i}")
                    for i, line in enumerate(content.splitlines(), 1))
        if (len(rows) != getattr(manifest, f"{kind}_count") or
                digest.hexdigest() != getattr(manifest, f"{kind}s_sha256")):
            raise ValueError(f"{path.name}: count or fingerprint mismatch")
    return rows


def _alias(alias, subjects, sources):
    source = sources.get(alias.source)
    if not source or source.purpose != "terminology" or not set(subjects) <= set(source.applies_to):
        raise ValueError(f"{subjects}: invalid alias source {alias.source}")
    telugu = any("\u0c00" <= c <= "\u0c7f" for c in alias.value)
    if telugu != (alias.language == "te"):
        raise ValueError(f"{subjects}: alias script mismatch")


def _names(rows, sources, extra=None):
    result = {}
    for row in rows:
        aliases = row.aliases + (extra.get(row.id, ()) if extra else ())
        for alias in aliases:
            _alias(alias, (row.id,), sources)
        for spelling in (row.name, *(a.value for a in aliases)):
            key = normalize(spelling)
            if not key or key in result:
                raise ValueError(f"{row.id}: empty or ambiguous alias {spelling}")
            result[key] = row.id
    return MappingProxyType(result)


@dataclass(frozen=True)
class _Expansion:
    present: frozenset[str]
    unresolved: frozenset[str]


def _expand(ingredients):
    paths = {}

    def expand(key, trail):
        if key in trail:
            raise ValueError(f"ingredient cycle at {key}")
        if key not in ingredients:
            raise ValueError(f"unknown ingredient {key}")
        if key not in paths:
            item = ingredients[key]
            _unique(item.includes, f"{key} constituent")
            if item.policy != "unresolved" and bool(item.includes) != (item.policy == "compound"):
                raise ValueError(f"{key}: compound needs an explicit composition")
            _unique(item.categories, f"{key} category")
            for category in item.categories:
                if (category not in ingredients or ingredients[category].policy != "category"
                        or item.policy == "category" or category in item.includes):
                    raise ValueError(f"{key}: invalid category membership {category}")
            # Membership establishes presence only. A category selected as an
            # ingredient is an unresolved choice, even if another path is specific.
            members = {key, *item.categories}
            unresolved = {key} if item.policy in {"category", "unresolved"} else set()
            for child in item.includes:
                nested = expand(child, trail | {key})
                members.update(nested.present)
                unresolved.update(nested.unresolved)
            policies = {ingredients[x].policy for x in members}
            for name in (item.name, *(a.value for a in item.aliases)):
                if dietary_conflict(name, True, False) and not policies & {"egg", "meat", "unresolved"}:
                    raise ValueError(f"{key}: incompatible vegetarian metadata")
                if dietary_conflict(name, False, True) and not policies & {"dairy", "other_animal", "unresolved"}:
                    raise ValueError(f"{key}: incompatible vegan metadata")
            paths[key] = _Expansion(frozenset(members), frozenset(unresolved))
        return paths[key]

    for key in ingredients:
        expand(key, set())
    return paths


@dataclass(frozen=True)
class Composition:
    present: frozenset[str]
    unresolved: frozenset[str]
    policies: frozenset[str]
    complete: bool

    def status(self, key):
        if key in self.present:
            return "present"
        return "absent" if self.complete else "unknown"

    def supports(self, diet):
        if diet == "non_vegetarian":
            return bool(self.policies & {"egg", "meat"})
        if diet not in {"vegetarian", "vegan"}:
            return False
        blocked = {"egg", "meat"}
        if diet == "vegan":
            blocked.update(("dairy", "other_animal"))
        return self.complete and not self.policies & blocked


def _validate(p, ingredients, paths, sources):
    def check(key, purposes):
        src = sources.get(key)
        if not src or src.purpose not in purposes or p.id not in src.applies_to:
            raise ValueError(f"{p.id}: missing or out-of-scope source {key}")

    check(p.source, {"recipe"})
    if p.price.kind != "unknown":
        raise ValueError(f"{p.id}: reference recipes cannot assert offer prices")
    if p.review == "accepted" and not p.decision:
        raise ValueError(f"{p.id}: missing review reference")
    _unique((c.dimension for c in p.sensory), f"{p.id} sensory dimension")
    for c in p.sensory:
        _unique(c.sources, f"{p.id} sensory source")
        for key in c.sources:
            check(key, {"recipe"} if c.kind == "description" else {"sensory_assessment"})
            if c.kind == "description" and key != p.source:
                raise ValueError(f"{p.id}: description from a different recipe")
    _unique(((c.role, c.state, key) for c in p.components for key in c.items), f"{p.id} ingredient path")
    present, absent, unresolved = set(), set(), set()
    roles = set()
    omitted = set()
    selected = set()
    conflict = p.diet == "conflicting" or any(c.review == "disputed" for c in p.sensory)
    for c in p.components:
        check(c.source, {"recipe", "component"})
        if sources[c.source].purpose == "recipe" and c.source != p.source:
            raise ValueError(f"{p.id}: another recipe cannot fill a missing component")
        for key in c.items:
            if key not in paths:
                raise ValueError(f"{p.id}: unknown ingredient {key}")
            if c.state == "present":
                roles.add(c.role)
                selected.add((c.role, key))
                present.update(paths[key].present)
                unresolved.update(paths[key].unresolved)
            elif c.state == "omitted":
                omitted.add((c.role, key))
            elif c.state == "absent":
                absent.add(key)
            elif c.state in {"unknown", "conflicting"}:
                unresolved.update(paths[key].present)
                conflict |= c.state == "conflicting"
    if conflict and p.review != "disputed":
        raise ValueError(f"{p.id}: dispute must be quarantined")
    if absent & (present | unresolved) or selected & omitted:
        raise ValueError(f"{p.id}: contradictory ingredient absence")
    if ("side" in roles) != (p.serving == "fresh_with_sides"):
        raise ValueError(f"{p.id}: serving scope contradicts side selection")
    if p.form == "plain" and "filling" in roles:
        raise ValueError(f"{p.id}: plain preparation with filling")
    if "filling" not in roles and any(c.part == "filling" for c in p.sensory):
        raise ValueError(f"{p.id}: sensory claim on missing filling")
    complete = p.coverage == "complete"
    required_roles = {"filled": {"filling"}, "coated": {"coating"}}.get(p.form, set())
    if p.form == "layered":
        if "base" not in roles or not roles & {"gravy", "marinade"}:
            raise ValueError(f"{p.id}: missing rice or main layer")
        stages = [s for s in p.methods if s in {"layered", "dum_cooked", "rested"}]
        if p.methods_complete and stages != ["layered", "dum_cooked", "rested"]:
            raise ValueError(f"{p.id}: invalid layered dum history")
    if set(p.methods) & {"deep_fried", "pan_fried", "tempered", "oiled_mould", "pan_cooked",
                         "fried_garnish", "fried_unspecified"}:
        required_roles.add("oil")
    if complete and (unresolved or not roles & {"base", "batter"} or not roles >= required_roles):
        raise ValueError(f"{p.id}: incomplete ingredient coverage")
    result = Composition(frozenset(present), frozenset(unresolved),
                         frozenset(ingredients[k].policy for k in present), complete)
    if p.diet not in {"unknown", "conflicting"} and not result.supports(p.diet):
        raise ValueError(f"{p.id}: unsupported diet {p.diet}")
    return result


@dataclass(frozen=True)
class Catalog:
    manifest: Manifest
    ingredients: Mapping[str, Ingredient]
    preparations: Mapping[str, Preparation]
    ingredient_names: Mapping[str, str]
    dish_names: Mapping[str, str]
    preparation_names: Mapping[str, str]
    composition: Mapping[str, Composition]
    dish_queries: Mapping[str, tuple[str, ...]] = field(default_factory=lambda: MappingProxyType({}))

    def ingredient(self, term):
        name = normalize(term)
        key = self.ingredient_names.get(name)
        if not key and name.endswith("s"):
            key = self.ingredient_names.get(name[:-1])
        return key

    def ingredient_status(self, preparation, term):
        composition = self.composition[preparation]
        name = normalize(term)
        if name in {"dairy", "meat"}:
            if name in composition.policies:
                return "present"
            return "absent" if composition.complete else "unknown"
        key = self.ingredient(term)
        if key == "frying_oil" and self.manifest.schema_version in {"1.2", "1.3", "1.4"}:
            # A named frying oil still meets a generic oil query. Ignore oil in a paste.
            row = self.preparations[preparation]
            if "deep_fried" in row.methods and any(
                part.role == "oil" and part.state == "present" and
                any("vegetable_oil" in self.ingredients[item].categories for item in part.items)
                for part in row.components
            ):
                return "present"
        if key == "cooking_oil" and composition.present & {"vegetable_oil", "frying_oil", "unspecified_oil"}:
            return "present"
        if key == "green_chilli" and "serrano" in composition.present and key not in composition.present:
            # The variety alone does not identify the colour at harvest.
            return "unknown"
        if key in {"whole_urad", "split_urad"} and "urad" in composition.present and not (
                composition.present & {"whole_urad", "split_urad", "urad_flour"}):
            # Earlier recipes name urad without resolving the form.
            return "unknown"
        if not key:
            if name in MEAT_PROTEINS and composition.complete and "meat" not in composition.policies:
                return "absent"
            return "unknown"
        return composition.status(key)

    def has_ingredient(self, preparation, term):
        """Check the required form independently of source-based exclusions."""
        if self.ingredient_status(preparation, term) != "present":
            return False
        key = self.ingredient(term)
        if self.manifest.schema_version not in {"1.3", "1.4"} and key not in {"sesame", "peanut"}:
            return True
        derivatives = _DERIVATIVES.get(key)
        if not derivatives or derivatives.isdisjoint(self.composition[preparation].present):
            return True

        def separate(item):
            return item == key or (item not in derivatives and any(
                separate(child) for child in self.ingredients[item].includes))

        return any(separate(item) for c in self.preparations[preparation].components
                   if c.state == "present" for item in c.items)

    def _titles(self, text, required, generic=()):
        """Yield each longest title and the unclaimed words immediately before it."""
        names = self.dish_names.keys() | self.preparation_names.keys() | self.dish_queries.keys() | set(generic)
        # A required compound such as idli rava can also contain a dish name.
        compounds = {name for name, key in self.ingredient_names.items()
                     if " " in name and self.ingredients[key].name in required}
        phrases = names | compounds | {name + "s" for name in compounds}
        words = normalize(text).split()
        longest = max((len(name.split()) for name in phrases), default=1)
        start = previous = 0
        while start < len(words):
            for end in range(min(len(words), start + longest), start, -1):
                term = " ".join(words[start:end])
                if term in phrases:
                    if term in names:
                        yield term, words[previous:start]
                    start = previous = end
                    break
            else:
                start += 1

    def title_mentions(self, text, required=()):
        return {name for name, _ in self._titles(text, required)}

    def title_ingredients(self, text, required, generic):
        """A separate qualifier binds, but words inside an indexed name do not."""
        longest = max((len(name.split()) for name in self.ingredient_names), default=0)
        for _, prefix in self._titles(text, required, generic):
            for size in range(min(len(prefix), longest), 0, -1):
                key = self.ingredient(" ".join(prefix[-size:]))
                if key:
                    yield self.ingredients[key].name
                    break

    def dish_ids(self, term):
        if term in self.dish_queries:
            return self.dish_queries[term]
        return (self.dish_names[term],) if term in self.dish_names else ()

    def variants(self, name):
        term = normalize(name)
        if term in self.preparation_names:
            return (self.preparations[self.preparation_names[term]],)
        dishes = self.dish_ids(term)
        return tuple(p for p in self.preparations.values() if p.dish in dishes)

    def summary(self):
        rows = self.preparations.values()
        return {
            "release": self.manifest.release,
            "families": len(self.manifest.families),
            "dishes": len(self.manifest.dishes),
            "preparations": len(rows),
            "ingredients": len(self.ingredients),
            "complete": sum(c.complete for c in self.composition.values()),
            "disputed": sum(p.review == "disputed" for p in rows),
            "accepted": sum(p.review == "accepted" for p in rows),
            "descriptions": sum(c.kind == "description" for p in rows for c in p.sensory),
            "assessed": sum(c.kind == "assessment" and c.review == "accepted"
                            for p in rows for c in p.sensory),
        }

    def inspect(self, key):
        p = self.preparations[key]
        dish = next(d for d in self.manifest.dishes if d.id == p.dish)
        family = next(f for f in self.manifest.families if f.id == dish.family)
        composition = self.composition[key]
        claims = {c.dimension: c.model_dump(mode="json") for c in p.sensory}
        sources = {p.source, dish.source, *(a.source for a in (*dish.aliases, *p.aliases)),
                   *(part.source for part in p.components),
                   *(source for claim in p.sensory for source in claim.sources)}
        sources.update(query.source for query in self.manifest.dish_queries if dish.id in query.dishes)
        return {
            "scope": self.manifest.scope,
            "release": self.manifest.release,
            "family": family.name,
            "dish": dish.model_dump(mode="json"),
            "preparation": p.model_dump(mode="json", exclude=set() if p.aliases else {"aliases"}),
            "bands": {d: claims.get(d, {}).get("band", "unknown") for d in get_args(Dimension)},
            "present": sorted(composition.present),
            "unresolved": sorted(composition.unresolved),
            "sources": [s.model_dump(mode="json") for s in self.manifest.sources if s.id in sources],
        }


def _layers(folder):
    """Use pinned package locations for ancestors, never a manifest path."""
    def read(root):
        return _parse(Manifest, (root / "manifest.json").read_text(encoding="utf-8"), "manifest.json")

    m = read(folder)
    parents = (PILOT, CANDIDATE, BATCH2, BATCH3)[:int(m.schema_version.split(".")[1])]
    layers = [(root, read(root)) for root in parents] + [(folder, m)]
    for i, (_, part) in enumerate(layers):
        if not part.release.startswith(f"1.{i}.") or (i and part.parent != layers[i - 1][1].release):
            raise ValueError("invalid snapshot parent or release")
        if part.release == "1.0.0" and part.parent is not None:
            raise ValueError("initial pilot cannot have a parent")
        if part.schema_version != f"1.{i}" or (i < len(layers) - 1 and part.release != f"1.{i}.0"):
            raise ValueError("invalid packaged parent")
        if i < 2 and part.ingredient_aliases:
            raise ValueError("extended aliases require schema 1.2")
        if i < 3 and part.dish_queries:
            raise ValueError("dish queries require schema 1.3")
        _unique((group.id for group in part.ingredient_aliases), "ingredient alias target")
    return layers


def load(folder: Path = PILOT) -> Catalog:
    """Validate before returning. A failed load cannot change a previously loaded snapshot."""
    layers = _layers(folder)
    m = layers[-1][1]
    m = m.model_copy(update={field: tuple(row for _, part in layers for row in getattr(part, field))
                             for field in ("families", "dishes", "sources", "ingredient_aliases", "dish_queries")})
    ingredients = _rows(layers, "ingredient", Ingredient)
    preparations = _rows(layers, "preparation", Preparation)
    if m.schema_version == "1.0" and any(p.aliases or "oiled_mould" in p.methods for p in preparations):
        raise ValueError("preparation aliases and oiled moulds require schema 1.1")
    if m.schema_version in {"1.0", "1.1"} and any(set(p.methods) & {"ground", "pan_cooked"} for p in preparations):
        raise ValueError("grinding and pan cooking require schema 1.2")
    stages = {"roasted", "leavened", "fried_garnish", "water_soaked", "yogurt_dressed", "pressure_cooked", "reduced"}
    if m.schema_version not in {"1.3", "1.4"} and any(stages.intersection(p.methods) for p in preparations):
        raise ValueError("extended preparation stages require schema 1.3")
    dum_stages = {"parboiled", "simmered", "fried_unspecified", "layered", "dum_cooked", "rested"}
    if m.schema_version != "1.4" and any(
        p.form == "layered" or dum_stages.intersection(p.methods) or
        any(c.role in {"gravy", "onion_fry", "egg_fry", "finish"} for c in p.components)
        for p in preparations
    ):
        raise ValueError("layered preparation evidence requires schema 1.4")
    all_rows = (*m.families, *m.dishes, *ingredients, *preparations)
    _unique((r.id for r in (*all_rows, *m.sources)), "stable ID")
    _unique((s.url for s in m.sources), "source URL")
    _unique((normalize(p.name) for p in preparations), "preparation name")
    _unique((normalize(f.name) for f in m.families), "family name")
    _unique(((p.dish, normalize(p.scope)) for p in preparations), "preparation scope")
    subjects = {r.id for r in all_rows}
    sources = {s.id: s for s in m.sources}
    for s in m.sources:
        _unique(s.applies_to, f"{s.id} subject")
        if not set(s.applies_to) <= subjects:
            raise ValueError(f"{s.id}: unknown source subject")
    families = {f.id for f in m.families}
    dishes = {d.id for d in m.dishes}
    if {d.family for d in m.dishes} != families:
        raise ValueError("unknown or unused family")
    for d in m.dishes:
        source = sources.get(d.source)
        if (d.family not in families or not source or source.purpose != "recipe" or
                not any(p.dish == d.id and p.id in source.applies_to for p in preparations)):
            raise ValueError(f"{d.id}: invalid family or identity source")
    if {p.dish for p in preparations} != dishes:
        raise ValueError("unknown or unused dish identity")
    by_id = {i.id: i for i in ingredients}
    paths = _expand(by_id)
    composition = {p.id: _validate(p, by_id, paths, sources) for p in preparations}
    extra = {}
    for group in m.ingredient_aliases:
        extra[group.id] = extra.get(group.id, ()) + group.aliases
    if extra.keys() - by_id.keys():
        raise ValueError("unknown ingredient alias target")
    ingredient_names = _names(ingredients, sources, extra)
    dish_names = _names(m.dishes, sources)
    # Only explicitly indexed variants narrow a dish query to one formulation.
    preparation_names = _names((p for p in preparations if p.aliases), sources)
    if (dish_names.keys() & preparation_names.keys() or
            ingredient_names.keys() & (dish_names.keys() | preparation_names.keys())):
        raise ValueError("ambiguous alias across identities")
    queries = {}
    canonical = {normalize(d.name) for d in m.dishes}
    for query in m.dish_queries:
        term = normalize(query.value)
        _unique(query.dishes, "query dish")
        _alias(query, query.dishes, sources)
        if (not term or term in queries or term in ingredient_names or term in preparation_names
                or term in canonical or not set(query.dishes) <= dishes
                or dish_names.get(term) != query.extends
                or query.extends and (query.extends not in query.dishes or len(query.dishes) < 2)):
            raise ValueError(f"ambiguous alias or invalid query scope: {term}")
        queries[term] = query.dishes
    return Catalog(m, MappingProxyType(by_id), MappingProxyType({p.id: p for p in preparations}),
                   ingredient_names, dish_names, preparation_names, MappingProxyType(composition),
                   MappingProxyType(queries))
