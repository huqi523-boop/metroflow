CREATE TABLE IF NOT EXISTS station(
    id INTEGER PRIMARY KEY CHECK(id > 0),
    name TEXT NOT NULL CHECK(length(trim(name)) > 0),
    lon REAL NOT NULL CHECK(lon BETWEEN -180 AND 180),
    lat REAL NOT NULL CHECK(lat BETWEEN -90 AND 90)
) STRICT;
CREATE TABLE IF NOT EXISTS metro_line(
    id INTEGER PRIMARY KEY CHECK(id > 0),
    name TEXT NOT NULL,
    color TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS station_line(
    station_id INTEGER NOT NULL REFERENCES station(id),
    line_id INTEGER NOT NULL REFERENCES metro_line(id),
    station_order INTEGER NOT NULL CHECK(station_order > 0),
    PRIMARY KEY(station_id,line_id),
    UNIQUE(line_id,station_order)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS edge(
    a INTEGER REFERENCES station(id), b INTEGER REFERENCES station(id),
    PRIMARY KEY(a,b), CHECK(a < b)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS alias(
    code TEXT PRIMARY KEY, station_id INTEGER NOT NULL REFERENCES station(id)
) STRICT;
CREATE TABLE IF NOT EXISTS calendar(
    day TEXT PRIMARY KEY, workday INTEGER NOT NULL CHECK(workday IN (0,1))
) STRICT;
CREATE TABLE IF NOT EXISTS batch(
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('station','od')),
    filename TEXT NOT NULL, source TEXT NOT NULL, sha256 TEXT NOT NULL,
    demo INTEGER NOT NULL CHECK(demo IN (0,1)),
    status TEXT NOT NULL CHECK(status IN ('ready','rejected')),
    rows INTEGER NOT NULL CHECK(rows >= 0), errors INTEGER NOT NULL CHECK(errors >= 0),
    issues TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
CREATE TABLE IF NOT EXISTS batch_day(
    batch INTEGER REFERENCES batch(id), day TEXT REFERENCES calendar(day),
    rows INTEGER NOT NULL CHECK(rows > 0),
    PRIMARY KEY(batch,day)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS import_scope(
    batch INTEGER PRIMARY KEY REFERENCES batch(id),
    start TEXT NOT NULL, end TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS import_audit(
    batch INTEGER PRIMARY KEY REFERENCES batch(id),
    source_rows INTEGER NOT NULL, stored_rows INTEGER NOT NULL,
    source_total INTEGER NOT NULL, stored_total INTEGER NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS station_flow(
    batch INTEGER, day TEXT, minute INTEGER CHECK(minute BETWEEN 0 AND 1430 AND minute%10=0),
    station_id INTEGER NOT NULL REFERENCES station(id),
    entries INTEGER NOT NULL CHECK(entries>=0), exits INTEGER NOT NULL CHECK(exits>=0),
    PRIMARY KEY(batch,day,minute,station_id),
    FOREIGN KEY(batch,day) REFERENCES batch_day(batch,day) DEFERRABLE INITIALLY DEFERRED
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS station_daily(
    batch INTEGER, day TEXT, station_id INTEGER NOT NULL REFERENCES station(id),
    entries INTEGER NOT NULL CHECK(entries>=0), exits INTEGER NOT NULL CHECK(exits>=0),
    PRIMARY KEY(batch,day,station_id),
    FOREIGN KEY(batch,day) REFERENCES batch_day(batch,day)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS od_flow(
    batch INTEGER, day TEXT, minute INTEGER CHECK(minute BETWEEN 0 AND 1430 AND minute%10=0),
    origin INTEGER NOT NULL REFERENCES station(id), destination INTEGER NOT NULL REFERENCES station(id),
    trips INTEGER NOT NULL CHECK(trips>=0),
    PRIMARY KEY(batch,day,minute,origin,destination),
    FOREIGN KEY(batch,day) REFERENCES batch_day(batch,day) DEFERRABLE INITIALLY DEFERRED
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS od_daily(
    batch INTEGER, day TEXT, origin INTEGER NOT NULL REFERENCES station(id),
    destination INTEGER NOT NULL REFERENCES station(id), trips INTEGER NOT NULL CHECK(trips>=0),
    PRIMARY KEY(batch,day,origin,destination),
    FOREIGN KEY(batch,day) REFERENCES batch_day(batch,day)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS peak_daily(
    batch INTEGER, day TEXT,
    period TEXT NOT NULL CHECK(period IN ('morning','evening')),
    origin INTEGER NOT NULL REFERENCES station(id),
    destination INTEGER NOT NULL REFERENCES station(id),
    trips INTEGER NOT NULL CHECK(trips>=0),
    PRIMARY KEY(batch,day,period,origin,destination),
    FOREIGN KEY(batch,day) REFERENCES batch_day(batch,day)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS release(
    id INTEGER PRIMARY KEY, label TEXT NOT NULL UNIQUE CHECK(length(trim(label))>0),
    demo INTEGER NOT NULL CHECK(demo IN (0,1)),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
CREATE TABLE IF NOT EXISTS release_day(
    release_id INTEGER REFERENCES release(id), kind TEXT CHECK(kind IN ('station','od')),
    day TEXT, batch INTEGER NOT NULL,
    PRIMARY KEY(release_id,kind,day),
    FOREIGN KEY(batch,day) REFERENCES batch_day(batch,day)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS release_od_pair(
    release_id INTEGER REFERENCES release(id),
    origin INTEGER NOT NULL REFERENCES station(id),
    destination INTEGER NOT NULL REFERENCES station(id),
    trips INTEGER NOT NULL CHECK(trips>=0),
    PRIMARY KEY(release_id,origin,destination)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS release_peak_flow(
    release_id INTEGER REFERENCES release(id),
    period TEXT NOT NULL CHECK(period IN ('morning','evening')),
    origin INTEGER NOT NULL REFERENCES station(id),
    destination INTEGER NOT NULL REFERENCES station(id),
    trips INTEGER NOT NULL CHECK(trips>=0),
    PRIMARY KEY(release_id,period,origin,destination)
) WITHOUT ROWID, STRICT;
CREATE TABLE IF NOT EXISTS settings(
    key TEXT PRIMARY KEY, value TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS app_user(
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE CHECK(length(trim(username)) > 0),
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin','operator','reviewer')),
    active INTEGER NOT NULL CHECK(active IN (0,1)),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
CREATE TABLE IF NOT EXISTS session(
    token TEXT PRIMARY KEY,
    user_id INTEGER REFERENCES app_user(id),
    expires INTEGER NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS network_log(
    id INTEGER PRIMARY KEY, detail TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
