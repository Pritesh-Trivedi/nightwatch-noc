DGP1.eyJ2IjoxLCJyIjoiMjMxMTE1IiwibiI6IlByaXRlc2ggS2FtbGVzaCBUcml2ZWRpIiwicyI6MTc5NzIyNzA0ODI2NSwiYSI6eyJhMSI6IjI3MzA1OCIsImEyIjoiNjE3NTEuMjciLCJhMyI6IjE3IiwiYTQiOiI0Mi4wNSIsImE1IjoiTUgyNjU3LTMsTUgzMDMyLTEsTUg0NTAwLTEsTUg2NjI4LTIsTUg2NjI4LTMiLCJhNiI6IjYxNzYwLjEzIiwiYTciOiIxMyJ9LCJ0Ijp7ImExIjpbOTI1ODg0NCw5NjEzNzkwXSwiYTIiOls5MjYyNzkwLDkyNjI3OTBdLCJhMyI6WzkyNjg1NzcsOTI2ODU3N10sImE0IjpbOTI3NDI5OCw5Mjc0Mjk4XSwiYTUiOls5Mjc4NDI2LDkyNzg0MjZdLCJhNiI6WzkyODIwMjQsOTI4MjAyNF0sImE3IjpbOTI4NjgwMyw5Mjg2ODAzXX0sImNyIjo0MjYwMDYzLCJnIjo5NjMwMTc3fQ.15l3i15

# NightWatch

A telecom network operations console for investigating a finite 48-hour feed: traffic, planned/unplanned incidents, missing/decommissioned cells and sustained available-but-idle anomalies. Python/FastAPI/SQLite provides verified data; React/Vite/TypeScript provides the operations interface.

## Live Deployment

**Live application:** https://nightwatch-noc.onrender.com

**API documentation:** https://nightwatch-noc.onrender.com/docs

The hosted application uses deterministic synthetic demonstration data to protect personalized assessment records. Official assessment answers are generated locally using the supplied datasets.

Hosted on Render using a multi-stage Docker build, with React and FastAPI served through a single web service. The free hosting instance may experience cold starts after inactivity.
## Reproduce on Windows

Use Python 3.10 and Node.js 20.20.2 or a compatible newer Node release. From the cloned project root:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
```

Place your supplied `cells.csv`, `kpi_5min.csv`, `maintenance.csv` and, for the change request, `kpi_late.csv` in `data/`. The first three can alternatively be in the project root. Personalized CSVs and generated results are intentionally absent from Git; use your own assessment files with the expected schema. The finite grid is 2026-12-07 through 2026-12-09 UTC in five-minute slots.

```powershell
backend/.venv/Scripts/python.exe -m backend.pipeline --workers 4
backend/.venv/Scripts/python.exe -c "from backend.final_audit import preserve_baseline; print(preserve_baseline())"
backend/.venv/Scripts/python.exe -m backend.apply_change_request --late-file data/kpi_late.csv
backend/.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. The existing Vite proxy forwards `/api` to port 8000; FastAPI's OpenAPI reference is at `http://localhost:8000/docs`. Existing routes default to baseline; append `?dataset=revised` for the revised dataset. `/api/change-request` provides the original/revised comparison. Missing results return 503 instead of invented data.

## Verify

From the project root:

```powershell
backend/.venv/Scripts/python.exe -m pytest tests -q
backend/.venv/Scripts/python.exe -m backend.verify
backend/.venv/Scripts/python.exe -m backend.verify_source
backend/.venv/Scripts/python.exe -m backend.verify_change_request
```

Tests use synthetic fixtures and do not require personalized CSVs. The three verification commands after pytest require generated local data. Optional `python -m backend.verify_change_request --full-reference` separately rereads the original-plus-late feed to check incremental equivalence. Normal incremental execution does not reread the original KPI CSV. To type-check and build the frontend, use `npm run build` from `frontend/`.

## Engineering approach

CSV arrivals are streamed into bounded cell-based worker queues. Separate worker SQLite databases resolve duplicates using the highest ingest sequence, then process clean events chronologically. Integer counter differences/reset handling produce traffic. Qualifying cell outages are merged by strict same-site overlap; maintenance must fully contain the incident after IST-to-UTC conversion. Vendor PRB normalization follows observed formats, not the incorrect dictionary: ALPHA/BRAVO percentages, CHARLIE ratios.

The official late-feed update starts from a protected baseline copy, updates winning rows, recalculates changed cell histories and applies the three-slot incident rule globally. Original A1-A5 remain separately preserved; revised A6/A7 and supporting evidence are generated in ignored `output/change-request/`. No assessment answers are hardcoded into processing functions.

## Documentation and limitations

- [Backend setup, rules and evidence](backend/README.md)
- [Official change request and verified results](backend/OFFICIAL_CHANGE_REQUEST.md)
- [Engineering audit](backend/ENGINEERING_AUDIT.md)
- [Technical interview guide](backend/INTERVIEW_GUIDE.md)
- [Frontend documentation](frontend/README.md)

The pipeline finalizes a finite feed at EOF rather than providing continuously finalized watermark results. Sleeping detection is a conservative, explainable heuristic and has no ground-truth labels. Local performance depends on machine load and disk caching. Only one publisher should target a given output directory. Keep raw data, generated DBs, results, environments, caches and secrets out of Git. Local reports are not an official assessment receipt; only the assessment portal can issue one.
