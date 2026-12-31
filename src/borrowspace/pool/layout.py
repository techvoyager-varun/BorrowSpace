"""Catalog extensions for explicit file placement and verified secondary blocks."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS layout (
    id INTEGER PRIMARY KEY CHECK (id=1), policy TEXT NOT NULL,
    generation INTEGER NOT NULL, saved INTEGER NOT NULL
);
INSERT OR IGNORE INTO layout VALUES (1,'spread',0,-1);
CREATE TABLE IF NOT EXISTS copies (
    file_id TEXT NOT NULL, number INTEGER NOT NULL, disk TEXT REFERENCES members(id) NOT NULL,
    blob TEXT UNIQUE NOT NULL, length INTEGER NOT NULL, digest TEXT NOT NULL,
    PRIMARY KEY(file_id,number,disk),
    FOREIGN KEY(file_id,number) REFERENCES parts(file_id,number)
);
CREATE INDEX IF NOT EXISTS replica_usage ON copies(disk,length);
CREATE INDEX IF NOT EXISTS replica_file ON copies(file_id,disk,number);
CREATE TABLE IF NOT EXISTS access_checks (
    file_id TEXT NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL, revision INTEGER NOT NULL,
    devices TEXT NOT NULL, tested_at INTEGER NOT NULL,
    PRIMARY KEY(file_id,purpose)
);
CREATE TRIGGER IF NOT EXISTS forget_released_copies AFTER DELETE ON copies
BEGIN
    UPDATE access_checks SET revision=-1 WHERE file_id=OLD.file_id AND revision!=-1;
END;
""" + "".join(
    f"""CREATE TRIGGER IF NOT EXISTS change_{table}_{event} AFTER {event} ON {table}
        BEGIN UPDATE layout SET generation=generation+1; END;"""
    for table in ("members", "files")
    for event in ("INSERT", "DELETE", "UPDATE")
)


def dirty(db):
    db.execute("UPDATE layout SET generation=generation+1")


def mark_saved(db):
    db.execute("UPDATE layout SET saved=generation")


def hold_cleanup(db):
    # -1 means never saved. -2 keeps the previous map's blocks alive
    # from a relocation commit until the new kit is durable.
    db.execute("UPDATE layout SET saved=-2")


def cleanup_held(db):
    return bool(db.execute("SELECT 1 FROM layout WHERE saved=-2").fetchone())


def covers(db, ident, online):
    """Only used if a primary location is down. Never infer coverage from size alone."""
    if not online:
        return False
    params = ",".join("?" for _ in online)
    missing = db.execute(
        f"""SELECT 1 FROM parts p WHERE p.file_id=? AND p.disk NOT IN ({params})
            AND NOT EXISTS (SELECT 1 FROM copies c WHERE c.file_id=p.file_id
             AND c.number=p.number AND c.length=p.length AND c.disk IN ({params})) LIMIT 1""",
        (ident, *online, *online),
    ).fetchone()
    return not missing
