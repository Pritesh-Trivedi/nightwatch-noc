# Render synthetic demonstration deployment

The hosted container contains **only invented synthetic telemetry**, generated from code. It is not the personalized assessment dataset. A persistent banner on every SPA page identifies demo values as unofficial. `/api/deployment` also exposes this explicitly. Local `backend.main:app`, actual CSVs, baseline/revised databases and their outputs remain unchanged.

## Exact Render settings

After the project owner commits and pushes the deployment files (no commit was made by the assistant), use the connected public repository:

| Setting | Value |
| --- | --- |
| Service type | Web Service |
| Language / runtime | Docker |
| Branch | The branch containing these deployment files |
| Root directory | Leave blank (repository root) |
| Dockerfile path | `./Dockerfile` |
| Docker build context | `.` (repository root) |
| Instance type | Free (the selected 512 MB / 0.1 CPU offering) |
| Docker command override | Leave blank; use Dockerfile CMD |
| Health check path | `/api/health` |
| Persistent disk | None |
| Secrets / database uploads | None |

Render supplies `PORT`; the image binds `0.0.0.0:${PORT:-10000}`. The built-in environment defaults `NIGHTWATCH_STATIC_DIR=/app/static` and `NIGHTWATCH_DEMO_DIR=/app/demo` should not be overridden. In particular, do not set assessment `NIGHTWATCH_DB` paths or upload CSVs. Select **Deploy Web Service**. Later deploys can use **Manual Deploy → Deploy latest commit**. No external database, worker service, Node runtime process, Gunicorn or paid disk is required.

Render can build directly from the Dockerfile. See [Docker deployment](https://render.com/docs/docker) and [required host/port binding](https://render.com/docs/web-services). No Render credential or deploy-hook URL is included in the repository.

## What the image builds

1. Node 20 installs the committed lockfile with `npm ci` and compiles TypeScript/React using `npm run build`.
2. Python 3.10 installs the compatible backend requirements. `python -m backend.demo_data --destination /demo` streams deterministic invented CSVs for 48 cells / 16 sites across all 576 intervals into the existing one-worker pipeline. It then uses the existing incremental implementation for synthetic gap inserts/replacement and the revised three-slot rule. No actual source file is opened. Synthetic staging CSVs are automatically deleted.
3. The final image contains backend Python, compiled static assets and the two generated synthetic DBs, not the source CSVs or local outputs. It runs as an unprivileged user with one Uvicorn worker. No processing pipeline runs on web-service startup.

`backend.production:app` reuses the existing FastAPI API, then serves compiled `/assets` and SPA navigation. `/api`, unknown API paths, Swagger `/docs`, `/redoc` and `/openapi.json` preserve backend routing; unknown API/assets return 404 rather than HTML. Deep SPA links fall back to index.html. Only the static directory can be served; data/source files are never mounted as public files. A server-injected accessible banner labels every SPA page **SYNTHETIC DEMONSTRATION** without changing frontend source or local development behavior.

The demo includes invented planned/unplanned incidents, a two-slot event, an available zero-traffic run, gaps, duplicate replacement, a counter reset, decommissioning and late updates. IDs use the `DEMO` prefix. Values resembling A1-A7 in the comparison screen are derived demo values and are explicitly not official answers. Build metadata/timings can vary even though generated source measurements and calculated metrics are deterministic.

## Commands when Docker is available

From the repository root:

```powershell
docker build -t nightwatch-demo .
docker run --rm -p 8001:10000 -e PORT=10000 --memory=512m --cpus=0.1 nightwatch-demo
```

Use port 8001 to avoid disturbing the running local assessment service. Then verify:

```powershell
curl.exe http://localhost:8001/api/health
curl.exe http://localhost:8001/api/deployment
curl.exe http://localhost:8001/api/summary
curl.exe "http://localhost:8001/api/summary?dataset=revised"
curl.exe http://localhost:8001/api/change-request
```

Open `/`, a deep SPA route and `/docs`. Confirm the demo banner, working baseline/revised toggle and incident investigation. After Render deployment, repeat these checks against its returned `https://<service>.onrender.com` address. No deployed URL is claimed until Render returns a successful deployment.

## Local verification without Docker

Docker was unavailable on the assessment machine, so image assembly, Linux package installation and actual Render deployment cannot be claimed locally. The generator, production entry point, actual compiled frontend serving and both synthetic API datasets can be verified directly:

```powershell
python -m backend.demo_data --destination output/deployment-demo
python -m pytest tests/test_production.py -q
```

Executed checks passed: frontend TypeScript/production build; serving its actual compiled assets; SPA deep-link fallback and demo notice; Swagger; all nine existing endpoints for both synthetic versions; comparison, forensics, lineage and simulation routes; 48 demo-only cell IDs and 576 timeline positions; unknown API routing returns 404; tracked dataset/database/secret-file audit. Focused production tests passed. Docker image and hosted URL remain unverified until Render builds and deploys the pushed files.

The production app can also be launched on a separate port after setting `NIGHTWATCH_STATIC_DIR` to the absolute `frontend/dist` directory and `NIGHTWATCH_DEMO_DIR` to the absolute `output/deployment-demo` directory. Do not replace or restart the assessment server. These variables apply to `backend.production`, not the original application entry point.

## Security and free-service limitations

`.dockerignore` uses a default-deny build context with backend/frontend exceptions and explicit exclusions for CSVs, DBs, credentials, environments, caches, node_modules and builds. Assessment documentation/results and offline verification scripts are omitted. Docker COPY never references local `data/` or `output/`. `.gitignore` continues excluding generated demo DBs because they live under output; never force-add them.

The free service is for demonstration, not a production availability guarantee. Render spins free services down after 15 idle minutes; a new request can take about a minute to wake them. Its filesystem is ephemeral and no free persistent disk is available. DBs baked into the image remain available after restart; runtime changes are neither needed nor preserved. See [Render free-service limitations](https://render.com/docs/free).

The 0.1 CPU share can make simulations and cold starts noticeably slower. The demo has 48 rather than 480 cells to reduce resource use while preserving the full 48-hour grid. One Uvicorn process and a bounded concurrency limit reduce resource pressure, but no 512 MB Docker memory profile was measured locally. Excess concurrent requests can return 503. Swagger may require its external CDN to load browser assets. Demo images rebuild from source on deployment; no personalized records or official receipt are bundled.
