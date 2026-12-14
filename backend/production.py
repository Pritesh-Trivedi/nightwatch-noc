"""Single-process synthetic-demo host; local assessment entry point is unchanged."""
import os
import re
from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import HTMLResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from backend.main import create_app


def create_production_app(static_dir=None,demo_dir=None):
    static=Path(static_dir or os.environ.get('NIGHTWATCH_STATIC_DIR','/app/static')).resolve()
    demo=Path(demo_dir or os.environ.get('NIGHTWATCH_DEMO_DIR','/app/demo')).resolve()
    app=create_app(demo/'baseline/nightwatch.db',demo/'revised/nightwatch.db')
    app.title='NightWatch — Synthetic demonstration'

    @app.get('/api/deployment')
    def deployment():
        return {'mode':'synthetic_demo','synthetic':True,
                'notice':'All hosted telemetry, incidents and answer-like values are invented demonstration data, not official assessment answers.'}

    if (static/'assets').is_dir():
        app.mount('/assets',StaticFiles(directory=static/'assets'),name='assets')

    @app.get('/{path:path}',include_in_schema=False)
    def frontend(path:str):
        # Unknown API/docs/assets must never silently become SPA HTML.
        if path.split('/')[0] in {'api','docs','redoc','openapi.json','assets'}:
            raise HTTPException(404,'Not found')
        candidate=(static/path).resolve()
        if not candidate.is_relative_to(static):raise HTTPException(404,'Not found')
        if path and candidate.is_file() and candidate.suffix.lower()!='.html':return FileResponse(candidate)
        index=static/'index.html'
        if not index.is_file():raise HTTPException(503,'Frontend build unavailable')
        html=index.read_text(encoding='utf-8')
        banner='''<style>:root{--demo-height:64px}body{padding-top:var(--demo-height)!important}body>div#demo-notice{position:fixed;inset:0 0 auto;height:var(--demo-height);box-sizing:border-box;display:flex;align-items:center;z-index:2147483647;padding:8px 16px;background:#fff2c6;color:#352600;border-bottom:2px solid #a16e00;font:600 14px/1.4 system-ui}aside{top:var(--demo-height)!important}dialog::before{content:"SYNTHETIC DEMONSTRATION — invented telemetry";display:block;padding:10px 0;color:#ffd966;font:600 14px system-ui}@media(max-width:480px){:root{--demo-height:96px}}</style><div id="demo-notice" role="note" aria-label="Synthetic demonstration">SYNTHETIC DEMONSTRATION — All telemetry and displayed results are invented. These are not official assessment answers.</div>'''
        html=re.sub(r'(<body\b[^>]*>)',lambda match:match.group(1)+banner,html,count=1,flags=re.IGNORECASE)
        html=re.sub(r'<title>.*?</title>','<title>NightWatch — Synthetic demonstration</title>',html,flags=re.IGNORECASE)
        return HTMLResponse(html,headers={'Cache-Control':'no-cache'})
    return app


app=create_production_app()
