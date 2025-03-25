import argparse, json, sqlite3, sys
from pathlib import Path
from .ledger import transaction, apply, overdue


def main():
    p = argparse.ArgumentParser(
        description="Maintain a library shelf from an ordered event journal"
    )
    p.add_argument("database", type=Path)
    commands = p.add_subparsers(dest="action", required=True)
    commands.add_parser("import")
    commands.add_parser("export")
    commands.add_parser("status")
    report = commands.add_parser("overdue")
    report.add_argument("first_month")
    report.add_argument("as_of")
    args = p.parse_args()
    try:
        if args.action != "import" and not args.database.is_file():
            raise ValueError("import the first event before reading")
        with transaction(args.database, readonly=args.action != "import") as db:
            if args.action == "import":
                n = 0
                for i, line in enumerate(sys.stdin, 1):
                    if not line.strip():
                        continue
                    try:
                        apply(db, json.loads(line))
                    except (ValueError, sqlite3.IntegrityError) as e:
                        raise ValueError(f"line {i}: {e}") from e
                    n += 1
            elif args.action == "export":
                for row in db.execute("SELECT arguments FROM journal ORDER BY id"):
                    print(row[0])
            elif args.action == "status":
                for label, sql in [
                    (
                        "shelf",
                        "SELECT barcode,title,reader,due FROM copies LEFT JOIN active USING(barcode,title) ORDER BY barcode",
                    ),
                    ("queue", "SELECT * FROM waiting ORDER BY title,position"),
                ]:
                    print(
                        json.dumps(
                            {label: [dict(x) for x in db.execute(sql)]},
                            ensure_ascii=False,
                        )
                    )
            else:
                for month, days in overdue(db, args.first_month, args.as_of):
                    print(month, days, sep="\t")
        if args.action == "import":
            print(n, "events recorded")
    except (sqlite3.Error, ValueError, OSError, OverflowError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
