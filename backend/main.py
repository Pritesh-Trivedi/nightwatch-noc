"""Read-only FastAPI service. Start: python -m uvicorn backend.main:app --port 8000."""
import json
import logging
import os
import sqlite3
from pathlib import Path
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from backend.config import DATABASE, INTERVALS, timestamp
from backend.database import document, read_database
from backend import schemas
from backend.publication import comparison_from_database
from backend.advanced_api import register_advanced


def create_app(database=None, revised_database=None):
    app = FastAPI(title="NightWatch Network Operations API", version="1.0.0")
    app.state.database = Path(database or os.environ.get("NIGHTWATCH_DB", DATABASE))
    app.state.revised_database = Path(revised_database or os.environ.get(
        "NIGHTWATCH_REVISED_DB", app.state.database.parent / "change-request" / "nightwatch.db"))
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                       allow_methods=["GET"], allow_headers=["*"])

    def connection(dataset: Literal["baseline", "revised"] = Query(default="baseline")):
        try:
            selected = app.state.database if dataset == "baseline" else app.state.revised_database
            with read_database(selected) as db:
                if document(db, "ready") is not True:
                    raise sqlite3.DatabaseError("Processing not complete")
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {"cells", "readings", "states", "intervals", "maintenance", "sleeping", "documents"} <= tables:
                    raise sqlite3.DatabaseError("Required database tables are unavailable")
                # Check required publication artifacts rather than reporting a partial DB ready.
                for name in ("summary", "timeline", "incidents", "sleeping-cells", "diagnostics"):
                    if db.execute("SELECT 1 FROM documents WHERE name=?", (name,)).fetchone() is None:
                        raise sqlite3.DatabaseError(f"Missing {name}")
                yield db
        except (sqlite3.Error, OSError, json.JSONDecodeError) as error:
            logging.getLogger(__name__).warning("NightWatch database unavailable: %s", error)
            raise HTTPException(status_code=503, detail="Results unavailable; run the NightWatch pipeline first") from error

    @app.get("/api/health", response_model=schemas.Health)
    def health(db=Depends(connection)):
        return {"status": "ready"}

    @app.get("/api/summary", response_model=schemas.Summary)
    def summary(db=Depends(connection)):
        return document(db, "summary")

    @app.get("/api/cells", response_model=list[schemas.Cell])
    def cells(db=Depends(connection)):
        return [dict(r) for r in db.execute("SELECT * FROM cells ORDER BY cell_id")]

    @app.get("/api/timeline", response_model=list[schemas.TimelinePoint])
    def timeline(db=Depends(connection)):
        return document(db, "timeline")

    @app.get("/api/snapshot", response_model=schemas.Snapshot)
    def snapshot(interval: int = Query(default=288, ge=0, lt=INTERVALS), db=Depends(connection)):
        rows = db.execute("""
            SELECT c.cell_id, c.site_id, c.cluster, c.vendor, s.state,
                   r.traffic_bytes/1e9 AS traffic_gb, r.prb_pct, r.avail_sec, r.rrc_conn
            FROM states s JOIN cells c ON c.cell_id=s.cell_id
            LEFT JOIN readings r ON r.cell_id=s.cell_id AND r.interval=s.interval
            WHERE s.interval=? ORDER BY c.cell_id
        """, (interval,))
        return {"interval": interval, "ts": timestamp(interval), "cells": [dict(r) for r in rows]}

    @app.get("/api/incidents", response_model=list[schemas.Incident])
    def incidents(db=Depends(connection)):
        return document(db, "incidents")

    @app.get("/api/sleeping-cells", response_model=list[schemas.SleepingCell])
    def sleeping(db=Depends(connection)):
        return document(db, "sleeping-cells")

    @app.get("/api/cells/{cell_id}/history", response_model=schemas.History)
    def history(cell_id: str, db=Depends(connection)):
        if db.execute("SELECT 1 FROM cells WHERE cell_id=?", (cell_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Unknown cell ID")
        rows = db.execute("""
            SELECT s.interval, i.ts, r.traffic_bytes/1e9 AS traffic_gb, r.prb_pct,
                   r.avail_sec, r.rrc_conn, s.state
            FROM states s JOIN intervals i ON i.interval=s.interval
            LEFT JOIN readings r ON r.cell_id=s.cell_id AND r.interval=s.interval
            WHERE s.cell_id=? ORDER BY s.interval
        """, (cell_id,))
        return {"cell_id": cell_id, "readings": [dict(r) for r in rows]}

    @app.get("/api/diagnostics", response_model=schemas.Diagnostics)
    def diagnostics(db=Depends(connection)):
        result = document(db, "diagnostics")
        # Never present baseline benchmark measurements as revised-rule measurements.
        benchmarks = Path(db.execute("PRAGMA database_list").fetchone()[2]).parent / "benchmarks.json"
        if benchmarks.exists():
            try:
                result["benchmarks"] = json.loads(benchmarks.read_text(encoding="utf-8"))["benchmarks"]
            except (ValueError, KeyError, OSError) as error:
                raise HTTPException(status_code=503, detail="Benchmark results could not be read") from error
        return result

    @app.get("/api/change-request")
    def change_request():
        try:
            with read_database(app.state.revised_database) as db:
                return comparison_from_database(db)
        except (sqlite3.Error, OSError, ValueError) as error:
            raise HTTPException(status_code=503, detail="Verified change-request results unavailable") from error

    register_advanced(app, connection)
    return app


app = create_app()
