from fastapi.testclient import TestClient
from backend.production import create_production_app
from backend.demo_data import build_demo
from backend.config import OUTPUT
import pytest


def test_demo_generator_protects_assessment_output():
    with pytest.raises(ValueError,match='protected'):
        build_demo(OUTPUT)


def test_spa_and_api_routing_keep_docs_and_synthetic_notice(tmp_path,synthetic_database):
    import shutil
    static=tmp_path/'static';static.mkdir();(static/'assets').mkdir()
    (static/'index.html').write_text('<html><body style="margin:0"><div id="root"></div></body></html>')
    (static/'assets/app.js').write_text('console.log("fixture")')
    for version in ('baseline','revised'):
        (tmp_path/version).mkdir()
        shutil.copyfile(synthetic_database,tmp_path/version/'nightwatch.db')
    with TestClient(create_production_app(static,tmp_path)) as client:
        for path in ('/','/investigate/cell'):
            r=client.get(path)
            assert r.status_code==200 and 'SYNTHETIC DEMONSTRATION' in r.text
        assert client.get('/api/health').json()=={'status':'ready'}
        assert client.get('/api/health?dataset=revised').status_code==200
        assert client.get('/api/deployment').json()['synthetic'] is True
        assert client.get('/api/does-not-exist').status_code==404
        assert client.get('/assets/missing.js').status_code==404
        assert client.get('/assets/app.js').status_code==200
        assert client.get('/docs').status_code==200
        assert client.get('/openapi.json').status_code==200
