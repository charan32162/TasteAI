"""Content-keyed snapshots of public menu rows, never queries, profiles or rankings."""
import json
from functools import lru_cache
from types import SimpleNamespace

from sqlalchemy import Text, cast, select

from .models import Dish, Restaurant


@lru_cache(maxsize=1536)
def _decode(key, name, description, cuisine, price, vegetarian, ingredients, attributes, source, venue):
    return SimpleNamespace(id=key, name=name, description=description, cuisine=cuisine,
                           price_inr=price, vegetarian=vegetarian, ingredients=json.loads(ingredients),
                           attributes=json.loads(attributes), source_label=source,
                           restaurant=SimpleNamespace(name=venue))


def catalog_rows(db):
    # Still consult the database for every request. Edits produce a new key,
    # deletes vanish and eligibility checks run again on every call.
    query = select(Dish.id, Dish.name, Dish.description, Dish.cuisine, Dish.price_inr,
                   Dish.vegetarian, cast(Dish.ingredients, Text), cast(Dish.attributes, Text),
                   Dish.source_label, Restaurant.name).join(Dish.restaurant)
    return [_decode(*row) for row in db.execute(query)]
