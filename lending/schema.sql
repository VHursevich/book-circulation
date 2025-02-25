CREATE TABLE IF NOT EXISTS copies(
 barcode TEXT PRIMARY KEY NOT NULL, title TEXT NOT NULL, acquired TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkout(
 id INTEGER PRIMARY KEY,
 barcode TEXT NOT NULL REFERENCES copies(barcode), reader TEXT NOT NULL,
 issued TEXT NOT NULL, due TEXT NOT NULL, returned TEXT, renewals INTEGER NOT NULL DEFAULT 0,
 CHECK(due>issued AND (returned IS NULL OR returned>=issued))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_at_a_time ON checkout(barcode) WHERE returned IS NULL;
CREATE TABLE IF NOT EXISTS holds(
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, reader TEXT NOT NULL,
 placed TEXT NOT NULL, closed TEXT, resolution TEXT CHECK(resolution IN ('collected','cancelled'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_hold ON holds(title,reader) WHERE closed IS NULL;
CREATE TABLE IF NOT EXISTS journal(
 id INTEGER PRIMARY KEY, day TEXT NOT NULL, action TEXT NOT NULL, arguments TEXT NOT NULL
);
CREATE VIEW IF NOT EXISTS active AS
 SELECT barcode,title,reader,issued,due,renewals FROM copies JOIN checkout USING(barcode)
 WHERE returned IS NULL;
CREATE VIEW IF NOT EXISTS waiting AS
 SELECT title,reader,placed,row_number() OVER (PARTITION BY title ORDER BY id) AS position
 FROM holds WHERE closed IS NULL;
