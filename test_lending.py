from lending.ledger import transaction, apply, overdue
from pathlib import Path
import tempfile, unittest, json, sqlite3


class Loans(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "test.db"
        self.events = list(
            map(json.loads, Path("examples/winter.jsonl").read_text().splitlines())
        )

    def load(self, n=9):
        with transaction(self.file) as db:
            for row in self.events[:n]:
                apply(db, row)

    def test_ledger(self):
        self.load()
        with transaction(self.file) as db:
            self.assertEqual(
                overdue(db, "2024-01-01", "2024-03-02"),
                [("2024-01-01", 1), ("2024-02-01", 3), ("2024-03-01", 2)],
            )
            self.assertEqual(
                overdue(db, "2024-01-01", "2024-01-31"), [("2024-01-01", 1)]
            )

    def test_queue(self):
        self.load(6)
        with transaction(self.file) as db:
            with self.assertRaisesRegex(ValueError, "waiting"):
                apply(db, dict(self.events[6], reader="51"))
            apply(db, self.events[6])
            self.assertEqual(
                db.execute("SELECT reader FROM waiting").fetchone()[0], "51"
            )

    def test_cancel(self):
        self.load(6)
        with transaction(self.file) as db:
            apply(db, dict(self.events[3], day="2024-02-02", action="cancel"))
            apply(db, dict(self.events[6], reader="51"))
            self.assertFalse(db.execute("SELECT * FROM waiting").fetchall())

    def test_queue_across_copies(self):
        self.load(4)
        with transaction(self.file) as db:
            apply(db, dict(self.events[0], barcode="N2", day="2024-01-23"))
            with self.assertRaises(ValueError):
                apply(db, dict(self.events[6], reader="51", barcode="N2"))

    def test_rollback(self):
        self.load(2)
        with self.assertRaises(sqlite3.IntegrityError):
            with transaction(self.file) as db:
                apply(db, self.events[2])
                apply(db, dict(self.events[2], reader="99"))
        with transaction(self.file) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM journal").fetchone()[0], 2
            )
            self.assertFalse(db.execute("SELECT * FROM active").fetchall())

    def test_renew(self):
        self.load(3)
        with transaction(self.file) as db:
            event = dict(action="renew", day="2024-01-30", barcode="N1")
            apply(db, event)
            with self.assertRaises(ValueError):
                apply(db, event)
            self.assertEqual(
                db.execute("SELECT due FROM active").fetchone()[0], "2024-02-13"
            )

    def test_no_renewal_while_waiting(self):
        self.load(4)
        with transaction(self.file) as db:
            with self.assertRaises(ValueError):
                apply(db, dict(day="2024-01-30", barcode="N1", action="renew"))

    def test_time_travel(self):
        self.load()
        with transaction(self.file) as db:
            with self.assertRaises(ValueError):
                apply(db, self.events[0])

    def test_unknown_copy(self):
        self.load(1)
        with transaction(self.file) as db:
            with self.assertRaises(ValueError):
                apply(db, self.events[7])
