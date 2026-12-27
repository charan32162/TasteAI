"""Held-out synthetic content-preference experiment. No personal histories or database access."""
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from statistics import mean

from tasteai.engine import diversify, parse_intent, rank_dishes
from tasteai.learning import personalize
from tasteai.models import Dish, FoodEvent, Restaurant, TasteProfile
from tasteai.providers import FictionalDemoProvider

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
TARGETS = [("cuisine", name) for name in (
    "North Indian", "Tamil", "Punjabi", "Bengali", "Maharashtrian", "Karnataka"
)] + [("ingredient", name) for name in ("rice", "lentils", "yogurt", "onion", "coconut", "milk")]


def relevant(dish, feature, target):
    return dish.cuisine == target if feature == "cuisine" else target in dish.ingredients


def metrics(rows, labels):
    top = rows[:10]
    gains = [int(item["dish_id"] in labels) for item in top]
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(labels), 10)))
    return {
        "precision@10": sum(gains) / 10,
        "ndcg@10": sum(g / math.log2(i + 2) for i, g in enumerate(gains)) / ideal,
        "cuisines@10": len({item["cuisine"] for item in top}),
    }


def evaluate():
    restaurant = Restaurant(name="Evaluation kitchen")
    dishes = [Dish(**vars(row), source_label="fictional demo", restaurant=restaurant)
              for row in FictionalDemoProvider().dishes()]
    dishes.sort(key=lambda d: hashlib.sha256(d.id.encode()).digest())
    training, holdout = dishes[:600], dishes[600:]
    profile = TasteProfile(user_id=1, features={}, feature_provenance={}, preferred_cuisines=[],
                           liked_ingredients=[], disliked_ingredients=[], dietary_restrictions=[])
    scores = []
    for feature, target in TARGETS:
        positive = [d for d in training if relevant(d, feature, target)][:4]
        negative = [d for d in training if not relevant(d, feature, target)][:4]
        assert len(positive) == len(negative) == 4
        events = [FoodEvent(user_id=1, dish_id=d.id, kind="tried", rating=5 if i < 4 else 1,
                            created_at=NOW - timedelta(days=i + 1))
                  for i, d in enumerate(positive + negative)]
        labels = {d.id for d in holdout if relevant(d, feature, target)}
        assert labels and not labels.intersection(e.dish_id for e in events)
        rows = rank_dishes(holdout, profile, [], [], parse_intent(""), limit=len(holdout))
        baseline = metrics(rows, labels)
        personalize(rows, dishes, profile, events, NOW, .3, "auto")
        rows.sort(key=lambda item: (-item["match_percent"], item["name"], item["dish_id"]))
        scores.append({"target": target, "feature": feature, "relevant": len(labels),
                       "baseline": baseline, "learned": metrics(rows, labels),
                       "diverse": metrics(diversify(rows, 10), labels)})
    return {
        "synthetic_profiles": len(scores), "training_pool": len(training),
        "held_out_dishes": len(holdout), "interactions_per_profile": 8,
        "macro": {variant: {metric: round(mean(row[variant][metric] for row in scores), 5)
                            for metric in scores[0][variant]} for variant in ("baseline", "learned", "diverse")},
        "cases": scores,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
