"""Offline validation and inspection, independent of the application database."""

import argparse
import json
from pathlib import Path

from ..food_request import parse_intent
from . import PILOT, load
from .screen import screen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=PILOT)
    parser.add_argument("--show", help="Preparation ID or exact dish name in any indexed language")
    parser.add_argument("--check", help="Explain Phase 4 mandatory checks for the selected recipe(s)")
    args = parser.parse_args()
    if args.check and not args.show:
        parser.error("--check requires --show")
    try:
        catalog = load(args.directory)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    result = catalog.summary()
    if args.show:
        keys = ([args.show] if args.show in catalog.preparations
                else [p.id for p in catalog.variants(args.show)])
        if not keys:
            parser.error("No exact preparation ID or dish name")
        result = [catalog.inspect(key) for key in keys]
        if args.check:
            intent = parse_intent(args.check, catalog=catalog)
            for key, row in zip(keys, result):
                check = screen(catalog, key, intent)
                row["screening"] = {"blockers": check.blockers, "recipe_eligible": check.eligible}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
