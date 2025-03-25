import sqlite3, json
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent


def fingerprint(db):
    # Compare only application objects. SQLite may maintain its own statistics.
    return [
        tuple(row)
        for row in db.execute(
            "SELECT type,name,sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' ORDER BY type,name"
        )
    ]


@contextmanager
def transaction(path, *, readonly=False, initialize=True):
    mode = "ro" if readonly else ("rwc" if initialize else "rw")
    memory = str(path) == ":memory:"
    url = ":memory:" if memory else Path(path).resolve().as_uri() + "?mode=" + mode
    db = sqlite3.connect(url, uri=not memory)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        if readonly:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
        schema = (BASE / "schema.sql").read_text()
        existing = fingerprint(db)
        if not existing and not readonly and initialize:
            # The bundled schema has simple DDL, with no compound triggers.
            # Execute each statement inside the same transaction as the import.
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
        else:
            reference = sqlite3.connect(":memory:")
            try:
                reference.executescript(schema)
                if existing != fingerprint(reference):
                    raise ValueError("not a supported lending ledger")
            finally:
                reference.close()
        yield db
        db.commit()
    finally:
        db.close()


def required(db, sql, *params):
    r = db.execute(sql, params).fetchone()
    if not r:
        raise ValueError("no matching copy, loan or hold")
    return r


def open_title(db, title, reader):
    return db.execute(
        "SELECT 1 FROM active WHERE reader=? AND title=?", (reader, title)
    ).fetchone()


def apply(db, event):
    if not isinstance(event, dict):
        raise ValueError("event must be an object")
    action = event.get("action")
    fields = {
        "add": {"barcode", "title"},
        "borrow": {"barcode", "reader"},
        "return": {"barcode"},
        "renew": {"barcode"},
        "hold": {"title", "reader"},
        "cancel": {"title", "reader"},
    }
    if (
        not isinstance(action, str)
        or action not in fields
        or set(event) != fields[action] | {"action", "day"}
    ):
        raise ValueError("unknown action or malformed fields")
    if any(
        not isinstance(v, str) or not v.strip() or v != v.strip()
        for v in event.values()
    ):
        raise ValueError("nonempty trimmed text required")
    day = event["day"]
    when = date.fromisoformat(day)
    if when.isoformat() != day:
        raise ValueError("use YYYY-MM-DD")
    last = db.execute("SELECT day FROM journal ORDER BY id DESC LIMIT 1").fetchone()
    if last and last["day"] > day:
        raise ValueError("events must be in chronological order")
    code = event.get("barcode")
    title = event.get("title")
    reader = event.get("reader")
    if action == "add":
        db.execute("INSERT INTO copies VALUES(?,?,?)", (code, title, day))
    elif action == "hold":
        required(db, "SELECT 1 FROM copies WHERE title=?", title)
        if open_title(db, title, reader):
            raise ValueError("reader already has this title")
        db.execute(
            "INSERT INTO holds(title,reader,placed) VALUES(?,?,?)", (title, reader, day)
        )
    elif action == "cancel":
        if not db.execute(
            "UPDATE holds SET closed=?,resolution='cancelled' WHERE title=? AND reader=? AND closed IS NULL",
            (day, title, reader),
        ).rowcount:
            raise ValueError("no pending hold")
    elif action == "return":
        if not db.execute(
            "UPDATE checkout SET returned=? WHERE barcode=? AND returned IS NULL",
            (day, code),
        ).rowcount:
            raise ValueError("copy is not out")
    elif action == "renew":
        loan = required(db, "SELECT * FROM active WHERE barcode=?", code)
        if (
            loan["renewals"] >= 1
            or loan["due"] < day
            or db.execute(
                "SELECT 1 FROM waiting WHERE title=?", (loan["title"],)
            ).fetchone()
        ):
            raise ValueError("renewal blocked by due date, earlier renewal or hold")
        due = (date.fromisoformat(loan["due"]) + timedelta(days=14)).isoformat()
        db.execute(
            "UPDATE checkout SET due=?,renewals=renewals+1 WHERE barcode=? AND returned IS NULL",
            (due, code),
        )
    else:
        title = required(db, "SELECT title FROM copies WHERE barcode=?", code)["title"]
        if open_title(db, title, reader):
            raise ValueError("reader already has this title")
        first = db.execute(
            "SELECT reader FROM waiting WHERE title=? AND position=1", (title,)
        ).fetchone()
        if first and first["reader"] != reader:
            raise ValueError("a reader is waiting ahead of this request")
        due = (when + timedelta(days=14)).isoformat()
        db.execute(
            "INSERT INTO checkout(barcode,reader,issued,due) VALUES(?,?,?,?)",
            (code, reader, day, due),
        )
        db.execute(
            "UPDATE holds SET closed=?,resolution='collected' WHERE title=? AND reader=? AND closed IS NULL",
            (day, title, reader),
        )
    db.execute(
        "INSERT INTO journal(day,action,arguments) VALUES(?,?,?)",
        (day, action, json.dumps(event, ensure_ascii=False, sort_keys=True)),
    )


def overdue(db, first, as_of):
    start = date.fromisoformat(first)
    end = date.fromisoformat(as_of)
    if (
        start.day != 1
        or start > end
        or start.isoformat() != first
        or end.isoformat() != as_of
    ):
        raise ValueError("use a month start and a cutoff in that month or later")
    # Renewals and returns after the cutoff must not revise the past.
    with transaction(":memory:") as past:
        for row in db.execute(
            "SELECT arguments FROM journal WHERE day<=? ORDER BY id", (as_of,)
        ):
            apply(past, json.loads(row[0]))
        past.execute("CREATE TEMP TABLE report(first_month,as_of)")
        past.execute("INSERT INTO report VALUES(?,?)", (first, as_of))
        past.execute("CREATE TEMP VIEW loans AS SELECT due,returned FROM checkout")
        return [
            tuple(x) for x in past.execute((BASE.parent / "overdue.sql").read_text())
        ]
