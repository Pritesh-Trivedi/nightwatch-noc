import json
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from backend.apply_change_request import apply_change, sha256
from backend.main import create_app
from backend.database import read_database, document
from backend.pipeline.cleaning import KPI_FIELDS
from conftest import kpi, write_csv


@pytest.fixture()
def published(synthetic_database, tmp_path):
    late = tmp_path/"late.csv"
    write_csv(late,KPI_FIELDS,[kpi(interval=3,seq=99,counter=200,avail=0)])
    output = tmp_path/"revised"
    apply_change(late,synthetic_database,output)
    return late,output,synthetic_database


@pytest.mark.parametrize("target,error", [("calculate_traffic",KeyboardInterrupt), ("aggregate",RuntimeError),
                                          ("publish_database",PermissionError)])
def test_failures_before_or_during_publication_preserve_last_results(published,target,error):
    late,output,baseline = published
    before,basehash=sha256(output/"nightwatch.db"),sha256(baseline)
    with TestClient(create_app(baseline,output/"nightwatch.db")) as client:
        expected=client.get('/api/change-request').json()
        with patch('backend.apply_change_request.'+target,side_effect=error('injected')):
            with pytest.raises(error):apply_change(late,baseline,output)
        assert sha256(output/"nightwatch.db")==before and sha256(baseline)==basehash
        assert client.get('/api/change-request').json()==expected
        assert client.get('/api/summary?dataset=revised').json()==expected['revised']


def test_invalid_late_input_preserves_published_results(published):
    late,output,baseline=published
    before=sha256(output/'nightwatch.db')
    write_csv(late,KPI_FIELDS,[kpi(avail=301)])
    with pytest.raises(ValueError):apply_change(late,baseline,output)
    assert sha256(output/'nightwatch.db')==before


def test_json_export_failure_cannot_mix_database_and_comparison(published):
    late,output,baseline=published
    write_csv(late,KPI_FIELDS,[kpi(interval=3,seq=99,counter=999,avail=0)])
    original=Path.write_text
    def fail_export(path,*args,**kwargs):
        if path.name=='answers.json.tmp':raise OSError('export interrupted')
        return original(path,*args,**kwargs)
    with patch.object(Path,'write_text',fail_export):
        with pytest.raises(OSError,match='export interrupted'):apply_change(late,baseline,output)
    # Old JSON is still present, but the API uses the complete new DB transaction.
    old=json.loads((output/'comparison.json').read_text())
    with TestClient(create_app(baseline,output/'nightwatch.db')) as client:
        summary=client.get('/api/summary?dataset=revised').json()
        comparison=client.get('/api/change-request').json()
        assert comparison['revised']==summary
        assert summary['total_traffic_gb']!=old['revised']['total_traffic_gb']
        assert comparison['execution']['elapsed_seconds']>0


def test_baseline_before_values_are_explicit(published):
    late,output,baseline=published
    with read_database(baseline) as base, read_database(output/'nightwatch.db') as revised:
        evidence=document(revised,'change_request')
        for row in evidence['traffic_recalculation']:
            expected=base.execute('SELECT COALESCE(SUM(traffic_bytes),0),COALESCE(SUM(counter_reset),0) FROM readings WHERE cell_id=?',(row['cell_id'],)).fetchone()
            assert (row['traffic_before_bytes'],row['resets_before'])==tuple(expected)


def test_comparison_works_without_json_exports(published):
    late,output,baseline=published
    # A separate DB-only publication verifies JSON is not an API dependency.
    import shutil
    isolated=output/'db-only';isolated.mkdir()
    shutil.copy2(output/'nightwatch.db',isolated/'nightwatch.db')
    with TestClient(create_app(baseline,isolated/'nightwatch.db')) as client:
        assert client.get('/api/change-request').status_code==200
