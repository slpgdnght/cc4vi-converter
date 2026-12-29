"""Clothing inventory: python -m cc4vi.converter.inventory <file or folder> [--csv report.csv]

The input files are never changed.
"""
import argparse
import collections
import csv
import pathlib
import sys

from cc4vi.converter import casp, dbpf

COLUMNS = ["file", "state", "category", "name", "gender", "age", "id", "detail"]


def scan(path):
    """One row for each CAS Part (or each error) of a .package."""
    rows = []

    def row(**values):
        rows.append({**dict.fromkeys(COLUMNS, ""), "file": str(path), **values})

    try:
        with open(path, "rb") as f:
            parts = [e for e in dbpf.read_index(f) if e.type == dbpf.CASP]
            if not parts:
                row(state="no garments", detail="It holds no CAS Part")
            for entry in parts:
                ident = f"{entry.instance:016X}"
                try:
                    part = casp.parse(dbpf.read_resource(f, entry))
                    state, category = casp.classify(part.body_type)
                    # Children's clothing uses another body: GTA VI does not have it.
                    if state == "clothing" and not part.age_gender & 0x70:
                        state = "incompatible"
                    row(state=state, category=category, name=part.name,
                        gender=casp.genders(part.age_gender), age=casp.ages(part.age_gender),
                        id=ident)
                except Exception as error:
                    row(state="error", id=ident, detail=str(error))
    except Exception as error:
        row(state="error", detail=str(error))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=pathlib.Path, help=".package or folder")
    parser.add_argument("--csv", type=pathlib.Path, default=pathlib.Path("report.csv"))
    args = parser.parse_args()

    if args.source.is_dir():
        files = sorted(p for p in args.source.rglob("*") if p.suffix.lower() == ".package")
    elif args.source.is_file():
        files = [args.source]
    else:
        sys.exit(f"Not found: {args.source}")
    if args.csv.suffix.lower() != ".csv":
        sys.exit("The report must end in .csv")

    rows = []
    for number, path in enumerate(files, 1):
        print(f"[{number}/{len(files)}] {path.name}", flush=True)
        rows += scan(path)

    with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, COLUMNS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)

    totals = collections.Counter(r["state"] for r in rows)
    print(f"\nFiles: {len(files)}")
    for state, amount in totals.most_common():
        print(f"  {state}: {amount}")
    for category, amount in collections.Counter(
            r["category"] for r in rows if r["state"] == "clothing").most_common():
        print(f"    - {category}: {amount}")
    print(f"Report: {args.csv.resolve()}")


if __name__ == "__main__":
    main()
