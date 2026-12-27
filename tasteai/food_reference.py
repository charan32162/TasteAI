"""USDA FoodData Central survey reference. Never infer a restaurant menu fact."""
import csv
import hashlib
import io
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

from fastapi import APIRouter, Query

URL = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_survey_food_csv_2020-10-30.zip"
SHA = "f1392ee1706010da236cd5283b7dc2bdad9140dd7baf0bc6c360051fac606c17"
FILE = Path(__file__).with_name("data") / "usda.json"
SELECT = re.compile(r"\b(biryani|naan|roti|dosa|pakora|puri|paratha|sambar|papad|ladoo|firni|barfi|"
                    r"upma|chutney|ghee|curry|basmati|masala|tamarind|mung|chickpeas|lentils)\b|"
                    r"^(Rice, (brown|white)|Coconut,|Mango,|Okra,|Spinach, raw|Cauliflower, raw)", re.I)
NUTRIENTS = {"1008": "kcal", "1003": "protein_g", "1004": "fat_g", "1005": "carbs_g"}
router = APIRouter()


def rows(archive, name):
    with archive.open(name + ".csv") as stream:
        yield from csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))


def number(value):
    if not value.strip():
        return None
    n = float(value)
    if not math.isfinite(n) or n < 0:
        raise ValueError("invalid amount")
    return n


def ingest(archive, previous=None):
    records, rejected, names = {}, [], set()
    for row in rows(archive, "food"):
        name = " ".join(row["description"].split())
        if not SELECT.search(name):
            continue
        key = row["fdc_id"]
        if not key.isdecimal() or row["data_type"] != "survey_fndds_food" or key in records or name.casefold() in names:
            rejected.append([key, "invalid or duplicate food"])
            continue
        names.add(name.casefold())
        records[key] = dict(id=key, name=name, per_100g=dict.fromkeys(NUTRIENTS.values()), components=[])
    for table in ("food_nutrient", "input_food"):
        for row in rows(archive, table):
            key = row["fdc_id"]
            if key not in records:
                continue
            record = records[key]
            try:
                if table == "input_food":
                    label = " ".join(row["sr_description"].split())
                    if label:
                        record["components"].append([int(row["seq_num"]), label, number(row["gram_weight"])])
                    continue
                nutrient = NUTRIENTS.get(row["nutrient_id"])
                if nutrient:
                    if record["per_100g"][nutrient] is not None:
                        raise ValueError("duplicate nutrient")
                    record["per_100g"][nutrient] = number(row["amount"])
            except (ValueError, KeyError) as error:
                rejected.append([key, table, str(error)])
    previous = previous or {}
    for key, record in records.items():
        record["components"].sort()
        if previous.get(key) == record:
            records[key] = previous[key]
    return records, rejected


def rebuild(path, target=FILE):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected source version. Review before importing.")
    old = json.loads(target.read_text(encoding="utf-8"))["records"] if target.exists() else {}
    with ZipFile(path) as archive:
        data, rejected = ingest(archive, old)
    if not data:
        raise ValueError("No reference foods")
    report = dict(source=URL, sha256=SHA, license="CC0-1.0", records=data, quarantine=rejected)
    if any(old.get(k) != v for k, v in data.items()) or old.keys() != data.keys() or not target.exists() or rejected:
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        temp.replace(target)
        catalog.cache_clear()
    return dict(foods=len(data), changed=sum(old.get(k) != v for k, v in data.items()),
                removed=len(old.keys()-data.keys()), quarantined=len(rejected),
                missing_values=sum(n is None for r in data.values() for n in r["per_100g"].values()))


@lru_cache(maxsize=1)
def catalog():
    return json.loads(FILE.read_text(encoding="utf-8"))["records"]


@router.get("/api/v1/reference")
def lookup(q: str = Query("", max_length=100)):
    aliases = {"biriyani": "biryani", "chapati": "roti", "dosai": "dosa", "burfi": "barfi"}
    words = [aliases.get(w, w) for w in q.casefold().split()]
    hits = [r for r in catalog().values() if all(w in r["name"].casefold() for w in words)]
    return {"source": URL, "total": len(catalog()), "matches": len(hits), "foods": hits}


if __name__ == "__main__":
    import sys
    print(json.dumps(rebuild(Path(sys.argv[1]))))
