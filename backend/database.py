"""Short-lived read-only connections; the pipeline is the only DB writer."""
from contextlib import contextmanager
import json
import sqlite3
from pathlib import Path


@contextmanager
def read_database(path):
    # FastAPI may enter a synchronous dependency and execute its route in different
    # thread-pool threads. Each request still owns its connection exclusively.
    connection = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True,
                                 timeout=5, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


def document(connection, name):
    row = connection.execute("SELECT payload FROM documents WHERE name=?", (name,)).fetchone()
    if row is None:
        raise sqlite3.DatabaseError(f"Required result missing: {name}")
    return json.loads(row[0])
