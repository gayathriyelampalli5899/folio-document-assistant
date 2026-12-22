"""One SQLite file, with all application data scoped to a random workspace."""

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager

import numpy as np

from .search import Source


class Conflict(Exception):
    pass


class Missing(Exception):
    pass


@contextmanager
def connect(path, write=False):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()


def initialize(path):
    path.parent.mkdir(exist_ok=True, parents=True)
    with connect(path) as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS workspaces (owner TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS files (
            owner TEXT, id TEXT, name TEXT, chunks TEXT, vectors BLOB, sample INTEGER,
            PRIMARY KEY(owner,id), UNIQUE(owner,name)
        );
        CREATE TABLE IF NOT EXISTS chats (
            owner TEXT, id TEXT, title TEXT, turns TEXT, updated INTEGER,
            PRIMARY KEY(owner,id)
        );
        """)


def insert(db, owner, source, sample=False):
    if db.execute("SELECT count(*) FROM files WHERE owner=?", (owner,)).fetchone()[0] >= 12:
        raise Conflict("This workspace holds up to 12 sources.")
    try:
        db.execute(
            "INSERT INTO files VALUES(?,?,?,?,?,?)",
            (
                owner,
                source.id,
                source.name,
                json.dumps(source.chunks),
                source.vectors.tobytes(),
                sample,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise Conflict("A source with this name already exists.") from exc


def seed(db, owner, examples):
    db.execute("INSERT INTO workspaces VALUES(?)", (owner,))
    for source in examples:
        insert(db, owner, source, True)


def listing(db, owner):
    files = db.execute("SELECT id,name,sample FROM files WHERE owner=? ORDER BY rowid", (owner,))
    chats = db.execute("SELECT id,title FROM chats WHERE owner=? ORDER BY updated DESC", (owner,))
    return {"sources": [dict(row) for row in files], "chats": [dict(row) for row in chats]}


def lookup(db, owner, file_id):
    row = db.execute("SELECT * FROM files WHERE owner=? AND id=?", (owner, file_id)).fetchone()
    if not row:
        raise Missing
    chunks = json.loads(row["chunks"])
    return Source(
        file_id,
        row["name"],
        chunks,
        np.frombuffer(row["vectors"], dtype=np.float32).reshape(len(chunks), -1),
    )


def history(db, owner, chat_id):
    if not chat_id:
        return []
    row = db.execute("SELECT turns FROM chats WHERE owner=? AND id=?", (owner, chat_id)).fetchone()
    if not row:
        raise Missing
    return json.loads(row[0])


def save(db, owner, chat_id, turns, turn):
    # Inference runs outside the transaction. Recheck inputs before committing.
    if len(history(db, owner, chat_id)) != len(turns):
        raise Conflict("Chat changed. Reopen it and try again.")
    available = {r[0] for r in db.execute("SELECT id FROM files WHERE owner=?", (owner,))}
    if not available.issuperset(turn["scope"]):
        raise Conflict("Source selection changed. Reload the page.")
    chat_id = chat_id or uuid.uuid4().hex
    db.execute(
        """INSERT INTO chats VALUES(?,?,?,?,?) ON CONFLICT(owner,id)
                DO UPDATE SET turns=excluded.turns, updated=excluded.updated""",
        (owner, chat_id, turn["question"][:80], json.dumps(turns + [turn]), time.time_ns()),
    )
    return chat_id


def remove(db, owner, file_id):
    db.execute("DELETE FROM files WHERE owner=? AND id=?", (owner, file_id))
    for row in db.execute("SELECT id,turns FROM chats WHERE owner=?", (owner,)).fetchall():
        if any(file_id in t["scope"] for t in json.loads(row["turns"])):
            db.execute("DELETE FROM chats WHERE owner=? AND id=?", (owner, row["id"]))
