"""Synthetic preference probes and in-memory seeding benchmark. No user data."""
import json
from collections import Counter
from statistics import mean
from time import perf_counter

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, joinedload

from tasteai.app import DEFAULT_FEATURES, seed_catalog
from tasteai.database import Base
from tasteai.engine import parse_intent, rank_dishes
from tasteai.models import Dish, TasteProfile


def evaluate():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    statements = Counter()

    @event.listens_for(engine, "before_cursor_execute")
    def count_reads(conn, cursor, statement, params, context, many):
        statements[statement.split()[0]] += 1

    report = {}
    with Session(engine) as db:
        for stage in ("empty", "repeat"):
            statements.clear()
            start = perf_counter()
            seed_catalog(db)
            report[stage] = {"selects": statements["SELECT"], "ms": round((perf_counter()-start)*1000, 2)}
        dishes = list(db.scalars(select(Dish).options(joinedload(Dish.restaurant))))
        by_id = {d.id: d for d in dishes}
        report["catalog"] = dict(Counter(d.attributes["dataset_metadata"]["diet"] for d in dishes))
        for variant in ("cold", "explicit", "explore"):
            errors, cuisines, violations = [], [], 0
            for target in (2, 5, 7, 9):
                for budget in (150, 300, 500):
                    person = TasteProfile(features={**DEFAULT_FEATURES, "spice": target},
                                          feature_provenance={} if variant == "cold" else {"spice": "explicit"},
                                          preferred_cuisines=[], liked_ingredients=[], disliked_ingredients=[],
                                          dietary_restrictions=["vegetarian"])
                    intent = parse_intent("different" if variant == "explore" else "", budget)
                    rows = rank_dishes(dishes, person, [], [], intent, limit=5)
                    if len(rows) != 5:
                        raise RuntimeError("Incomplete top five")
                    cuisines.append(len({row["cuisine"] for row in rows}))
                    for row in rows:
                        dish = by_id[row["dish_id"]]
                        violations += int(not dish.vegetarian or dish.price_inr > budget)
                        errors.append(abs(dish.attributes["spice"] - target))
            report[variant] = dict(spice_mae=round(mean(errors), 3),
                                   cuisines_at_5=round(mean(cuisines), 3), violations=violations,
                                   returned=len(errors))
    return report


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
