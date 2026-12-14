from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import pytest
from fastapi.testclient import TestClient
from backend.apply_change_request import apply_change,sha256
from backend.database import read_database,document
from backend.main import create_app
from backend.pipeline.cleaning import KPI_FIELDS
from backend.pipeline.cleaning import UPSERT,parse_reading
from backend.pipeline.traffic import calculate_traffic
from backend.pipeline.aggregation import save_document
from backend.investigation import compare_lineage,forensics
from conftest import kpi,write_csv


@pytest.fixture(scope='module')
def investigation_data(synthetic_database,tmp_path_factory):
    root=tmp_path_factory.mktemp('investigation')
    late=root/'late.csv'
    write_csv(late,KPI_FIELDS,[kpi(cell='C2',interval=2,seq=99,counter=1020,prb='.5'),
                              kpi(cell='C2',interval=3,seq=100,counter=1060,prb='.5'),
                              kpi(cell='C1',interval=3,seq=101,counter=200,avail=0)])
    apply_change(late,synthetic_database,root/'revised')
    return synthetic_database,root/'revised/nightwatch.db'


@pytest.fixture()
def client(investigation_data):
    with TestClient(create_app(*investigation_data)) as c:yield c


def test_forensics_actual_sectors_maintenance_and_missing_recovery(client):
    incident=client.get('/api/incidents').json()[0]
    response=client.get(f"/api/incidents/{incident['incident_id']}/forensics")
    assert response.status_code==200
    r=response.json()
    assert r['incident']==incident
    assert {s['cell']['cell_id'] for s in r['sectors']}=={'C1','C2'}
    assert r['observed_pattern']['sector_coverage']=='sector_specific'
    assert r['observed_pattern']['simultaneous_failure'] is None
    assert r['maintenance_windows'][0]['fully_contains_incident'] is True
    assert r['maintenance_windows'][0]['start_utc']=='2026-12-07T00:00:00Z'
    c1=next(s for s in r['sectors'] if s['cell']['cell_id']=='C1')
    assert c1['outages'][0]['recovery_ts'] is None
    assert c1['outages'][0]['recovery_uncertain'] is True
    assert c1['traffic']['during']['traffic_bytes']==80
    assert r['uncertainty']['missing_readings']>0
    assert r['inference']['physical_root_cause'] is None
    assert r['window']['start_interval']==0 and r['window']['end_interval_exclusive']==9


def test_forensic_recovery_needs_observed_available_slot(investigation_data,tmp_path):
    import shutil
    baseline,revised=investigation_data
    copy=tmp_path/'recovery.db';shutil.copy2(baseline,copy)
    # Forensics evidence deliberately adds an observed available slot to this isolated fixture.
    with sqlite3.connect(copy) as db:
        db.execute("INSERT INTO readings SELECT cell_id,3,'2026-12-07T00:15:00Z',999,200,10,5,0,10,300,20,10,0,1 FROM readings WHERE cell_id='C1' AND interval=2")
        db.execute("UPDATE states SET state='available' WHERE cell_id='C1' AND interval=3")
    with TestClient(create_app(copy,revised)) as c:
        incident=c.get('/api/incidents').json()[0]
        result=c.get(f"/api/incidents/{incident['incident_id']}/forensics").json()
        outage=result['sectors'][0]['outages'][0]
        assert outage['recovery_observed'] is True and outage['recovery_ts']=='2026-12-07T00:15:00Z'


@pytest.mark.parametrize('third_down,expected',[(False,'multi_sector'),(True,'site_wide')])
def test_forensics_coverage_and_simultaneous_observed_recovery(synthetic_database,tmp_path,third_down,expected):
    import shutil
    target=tmp_path/'sectors.db';shutil.copy2(synthetic_database,target)
    with sqlite3.connect(target) as db:
        db.row_factory=sqlite3.Row
        db.execute("UPDATE cells SET site_id='S1',cluster='CL-01',status='active',decommissioned_at=NULL WHERE cell_id='C3'")
        cells={r['cell_id']:dict(r) for r in db.execute('SELECT * FROM cells')}
        input_rows=[kpi(cell='C1',interval=3,seq=100,counter=200),
                    kpi(cell='C2',interval=1,seq=101,counter=1010,prb='.5',avail=0),
                    kpi(cell='C2',interval=2,seq=102,counter=1020,prb='.5',avail=0),
                    kpi(cell='C3',interval=1,seq=103,counter=20,avail=0 if third_down else 300),
                    kpi(cell='C3',interval=2,seq=104,counter=30,avail=0 if third_down else 300),
                    kpi(cell='C3',interval=3,seq=105,counter=40)]
        db.executemany(UPSERT,[parse_reading(r,cells) for r in input_rows])
        db.execute("UPDATE states SET state='missing' WHERE cell_id='C3'")
        for cell in cells:
            rows=calculate_traffic([dict(r) for r in db.execute('SELECT * FROM readings WHERE cell_id=? ORDER BY interval',(cell,))])
            for r in rows:
                db.execute('UPDATE readings SET traffic_bytes=?,counter_reset=?,contiguous=? WHERE cell_id=? AND interval=?',
                           (r['traffic_bytes'],r['counter_reset'],r['contiguous'],cell,r['interval']))
                db.execute('UPDATE states SET state=? WHERE cell_id=? AND interval=?',('down' if r['avail_sec']==0 else 'available',cell,r['interval']))
        incident=document(db,'incidents')[0]
        incident['affected_cells']=['C1','C2']+(['C3'] if third_down else [])
        save_document(db,'incidents',[incident])
    with TestClient(create_app(target)) as c:
        result=c.get(f"/api/incidents/{incident['incident_id']}/forensics").json()
        assert result['observed_pattern']['sector_coverage']==expected
        assert result['observed_pattern']['simultaneous_failure'] is True
        assert result['observed_pattern']['simultaneous_recovery'] is True


@pytest.mark.parametrize('path', ['/api/incidents/unknown/forensics','/api/cells/unknown/lineage'])
def test_unknown_entities(client,path):assert client.get(path).status_code==404


def test_lineage_first_normal_reset_missing_and_decommissioned(client):
    first=client.get('/api/cells/C1/lineage?interval=0').json()
    assert first['first_reading'] is True and first['calculated_traffic_bytes']==0
    assert 'First available' in first['explanation']
    normal=client.get('/api/cells/C1/lineage?interval=2').json()
    assert normal['calculated_traffic_bytes']==30 and normal['consecutive_reading'] is True
    assert normal['traffic_matches_stored'] is True
    reset=client.get('/api/cells/C2/lineage?interval=3').json()
    assert reset['counter_reset'] is True and reset['calculated_traffic_bytes']==10
    assert reset['consecutive_reading'] is False and 'across a gap' in reset['explanation']
    missing=client.get('/api/cells/C2/lineage?interval=2').json()
    assert missing['reading'] is None and missing['calculated_traffic_bytes'] is None
    assert missing['state']=='missing'
    decommissioned=client.get('/api/cells/C3/lineage?interval=2').json()
    assert decommissioned['state']=='decommissioned' and 'Expected silence' in decommissioned['explanation']


def test_lineage_insert_replace_normalization_and_discarded_evidence(client):
    inserted=client.get('/api/cells/C2/lineage?interval=2&dataset=revised').json()
    assert inserted['comparison']['change_type']=='inserted_by_late_feed'
    assert inserted['comparison']['baseline'] is None
    assert inserted['normalized_prb_pct']==50 and inserted['vendor_multiplier']==100
    replaced=client.get('/api/cells/C2/lineage?interval=3&dataset=revised').json()
    assert replaced['comparison']['change_type']=='replaced_by_higher_ingest_seq'
    assert replaced['calculated_traffic_bytes']==40
    assert replaced['discarded_duplicates_available'] is False
    assert replaced['discarded_duplicate_records'] is None


def test_lineage_indirectly_affected_successor(synthetic_database,tmp_path):
    late=tmp_path/'late.csv'
    write_csv(late,KPI_FIELDS,[kpi(interval=1,seq=99,counter=160,avail=0)])
    apply_change(late,synthetic_database,tmp_path/'revised')
    with TestClient(create_app(synthetic_database,tmp_path/'revised/nightwatch.db')) as c:
        result=c.get('/api/cells/C1/lineage?interval=2&dataset=revised').json()
        assert result['calculated_traffic_bytes']==20
        assert result['comparison']['change_type']=='indirectly_affected'
        assert result['comparison']['predecessor_counter_or_position_changed'] is True


def test_missing_other_version_is_explicitly_unavailable(synthetic_database,tmp_path):
    with TestClient(create_app(synthetic_database,tmp_path/'absent.db')) as c:
        r=c.get('/api/cells/C1/lineage?interval=1').json()
        assert r['comparison']['status']=='unavailable' and r['comparison']['change_type'] is None


@pytest.mark.parametrize('threshold,expected',[(1,1),(2,1),(3,0),(4,0),(6,0),(12,0)])
def test_simulator_thresholds_on_synthetic_data(client,threshold,expected):
    r=client.get(f'/api/simulations/incidents?min_intervals={threshold}').json()
    assert r['total_incidents']==expected and r['unofficial'] is True
    assert r['minimum_duration_minutes']==threshold*5 and r['official_min_intervals']==2
    assert r['difference_from_official']['total_incidents']==expected-1
    assert r['elapsed_seconds']>=0


def test_simulator_both_official_thresholds(client):
    for dataset,threshold in [('baseline',2),('revised',3)]:
        summary=client.get(f'/api/summary?dataset={dataset}').json()
        sim=client.get(f'/api/simulations/incidents?dataset={dataset}&min_intervals={threshold}').json()
        assert (sim['planned_incidents'],sim['unplanned_incidents'])==(summary['planned_incidents'],summary['unplanned_incidents'])
        assert sim['difference_from_official']=={'planned_incidents':0,'unplanned_incidents':0,'total_incidents':0}


@pytest.mark.parametrize('path', ['/api/simulations/incidents?min_intervals=0','/api/simulations/incidents?min_intervals=13',
    '/api/simulations/incidents?min_intervals=1.5','/api/simulations/incidents?dataset=invalid',
    '/api/cells/C1/lineage?interval=-1','/api/cells/C1/lineage?interval=576',
    '/api/incidents/S1-001-003/forensics?padding_intervals=13'])
def test_advanced_validation(client,path):assert client.get(path).status_code==422


def test_advanced_concurrent_requests_are_read_only(client,investigation_data,monkeypatch):
    baseline,revised=investigation_data
    hashes=[sha256(p) for p in investigation_data]
    original=Path.open
    def no_csv(path,*a,**kw):
        assert path.suffix.lower()!='.csv'
        return original(path,*a,**kw)
    monkeypatch.setattr(Path,'open',no_csv)
    incident=client.get('/api/incidents').json()[0]['incident_id']
    paths=[f'/api/incidents/{incident}/forensics','/api/cells/C1/lineage?interval=2',
           '/api/cells/C2/lineage?interval=2&dataset=revised','/api/simulations/incidents?min_intervals=1']*3
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(r.status_code==200 for r in pool.map(client.get,paths))
    assert [sha256(p) for p in investigation_data]==hashes
