"""Offline validation and inspection, independent of the application database."""

import argparse
import json
from pathlib import Path

from . import PILOT, load


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=PILOT)
    parser.add_argument("--show", help="Preparation ID or exact dish name in any indexed language")
    args = parser.parse_args()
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
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
