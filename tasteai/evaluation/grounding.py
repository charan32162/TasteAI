"""Separately authored, non-human checks of the deployed demo ranker."""
import json
from types import SimpleNamespace

from tasteai.engine import parse_intent, rank_dishes
from tasteai.lab import catalog_index


def check():
    items = catalog_index().items
    by_id = {d.id: d for d in items}
    demo = SimpleNamespace(name="Demo Kitchen 01")
    dishes = [SimpleNamespace(**vars(d), restaurant=demo, source_label="fictional demo") for d in items]
    profile = SimpleNamespace(features={}, feature_provenance={}, preferred_cuisines=[],
                              liked_ingredients=[], disliked_ingredients=[], dietary_restrictions=[])
    cases = [
        ("Something light for dinner", lambda d: d.attributes["dataset_metadata"]["meal_type"] == "main_course"),
        ("Rice lekunda breakfast kavali", lambda d: "rice" not in " ".join(d.ingredients)),
        ("Paneer vaddu, spicy ga undali", lambda d: "paneer" not in d.ingredients),
        ("Something crunchy without peanuts", lambda d: "peanuts" not in d.ingredients),
        ("spicy vegetarian dinner under 250, less spicy, no paneer",
         lambda d: d.price_inr <= 250 and d.vegetarian and "paneer" not in d.ingredients),
        ("Hyderabadi biriyani under 400", lambda d: d.price_inr <= 400 and "biryani" in d.name.lower()),
        ("no preference, surprise me", lambda d: True),
        ("anything vegan", lambda d: d.attributes["dataset_metadata"]["diet"] == "vegan"),
        ("Chicken biryani under 200", None), ("vegetarian chicken", None),
        ("high protein food using ingredients I already have", None), ("peanut allergy", None),
    ]
    total = invalid = violations = ungrounded = 0
    report = []
    for query, rule in cases:
        rows = rank_dishes(dishes, profile, [], [], parse_intent(query))
        bad = 0
        for row in rows:
            total += 1
            item = by_id[row["dish_id"]]
            bad += int(rule is None or not rule(item))
            citations = row["explanation"]["citations"]
            invalid += int(not citations or not all(c["dish_id"] == item.id and
                           c["source_label"] == "fictional demo" for c in citations))
            ungrounded += int(row["name"] != item.name or row["price_inr"] != item.price_inr)
        violations += bad
        report.append(dict(query=query, returned=len(rows), violations=bad, expected_empty=rule is None))
    return dict(queries=report, slots=total, violation_rate=violations/total,
                citation_validity=1-invalid/total, unsupported_name_or_price_rate=ungrounded/total)


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
