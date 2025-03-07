# Book circulation

Copy N1 is back on the shelf. Reader 51 is still waiting for it. Lending it to somebody else will fail, even if a second copy of the same title arrives.

~~~sh
python3 -m lending winter.sqlite import < examples/winter.jsonl
python3 -m lending winter.sqlite status
python3 -m lending winter.sqlite overdue 2024-01-01 2024-03-02
~~~

The example reports one overdue book-day in January, three in February and two in March. A loan due on January 30 and returned February 2 contributes one day in January and two in February. A second loan due on February 28 has no return entry. Leap day counts.

### Give N1 to the next reader

~~~sh
echo '{"action":"borrow","day":"2024-02-17","barcode":"N1","reader":"51"}' | python3 -m lending winter.sqlite import
python3 -m lending winter.sqlite export > journal.jsonl
python3 -m lending copy.sqlite import < journal.jsonl
~~~

Every command in an import batch must succeed for it to commit. Use export with a fresh database for replay. Imports append actions, so avoid replaying a journal into its source database. Keep reader IDs and journal files private.

| Action | Required fields besides day and action |
| --- | --- |
| add | barcode, title |
| borrow | barcode, reader |
| return, renew | barcode |
| hold, cancel | title, reader |

Use nonempty strings, chronological YYYY-MM-DD dates, and one JSON object per line. Same-day ties follow input order. Titles match exactly. Holds reserve the next available copy for the first person in line until collected or cancelled. Each reader may borrow one copy of a title. Loans last 14 days. Renew once for 14 more days up to and including the due date if nobody is waiting.

SQLite enforces one open loan per copy. The event journal, active loans and title queues change in one write transaction. Monthly reports replay only events through the requested day into an in-memory database and apply [overdue.sql](overdue.sql). Use the first day of a month as the start.

For Python 3.10+ with SQLite window functions. Run `python3 check.py` for the standalone SQL example and `python3 -m unittest` for the ledger, queue and rollback tests.
