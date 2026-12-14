"""Read-only verification of advanced endpoints against stored assessment data."""
import argparse
import json
from pathlib import Path
from fastapi.testclient import TestClient
from backend.config import DATABASE,OUTPUT
from backend.apply_change_request import sha256
from backend.database import read_database,document
from backend.main import create_app


def check(baseline=DATABASE,revised=OUTPUT/'phase4-verified/nightwatch.db'):
    baseline,revised=Path(baseline),Path(revised)
    before=[sha256(p) for p in (baseline,revised)]
    report={"forensics":{},"simulations":[],"lineage_examples":{},"read_only":False}
    with TestClient(create_app(baseline,revised)) as client:
        for dataset in ('baseline','revised'):
            incidents=client.get(f'/api/incidents?dataset={dataset}').json()
            for incident in incidents:
                response=client.get(f"/api/incidents/{incident['incident_id']}/forensics?dataset={dataset}")
                assert response.status_code==200,response.text
                result=response.json()
                assert result['incident']==incident
                assert len(result['sectors'])==3
                assert result['inference']['physical_root_cause'] is None
            report['forensics'][dataset]=len(incidents)
            summary=client.get(f'/api/summary?dataset={dataset}').json()
            for threshold in (1,2,3,4,6,12):
                response=client.get(f'/api/simulations/incidents?dataset={dataset}&min_intervals={threshold}')
                assert response.status_code==200,response.text
                result=response.json()
                if threshold==result['official_min_intervals']:
                    assert result['planned_incidents']==summary['planned_incidents']
                    assert result['unplanned_incidents']==summary['unplanned_incidents']
                    assert result['difference_from_official']['total_incidents']==0
                report['simulations'].append({k:result[k] for k in ('dataset','min_intervals','planned_incidents','unplanned_incidents','total_incidents','elapsed_seconds')})
        with read_database(revised) as db:
            db.execute('ATTACH DATABASE ? AS base',(baseline.resolve().as_uri()+'?mode=ro',))
            queries={
                'inserted_by_late_feed':"SELECT r.cell_id,r.interval FROM readings r LEFT JOIN base.readings b USING(cell_id,interval) WHERE b.cell_id IS NULL LIMIT 1",
                'replaced_by_higher_ingest_seq':"SELECT r.cell_id,r.interval FROM readings r JOIN base.readings b USING(cell_id,interval) WHERE r.ingest_seq>b.ingest_seq LIMIT 1",
                'indirectly_affected':"SELECT r.cell_id,r.interval FROM readings r JOIN base.readings b USING(cell_id,interval) WHERE r.ingest_seq=b.ingest_seq AND r.traffic_bytes!=b.traffic_bytes LIMIT 1",
                'first':"SELECT cell_id,MIN(interval) FROM readings GROUP BY cell_id LIMIT 1",
                'reset':"SELECT cell_id,interval FROM readings WHERE counter_reset=1 LIMIT 1",
                'missing':"SELECT cell_id,interval FROM states WHERE state='missing' LIMIT 1",
                'decommissioned':"SELECT cell_id,interval FROM states WHERE state='decommissioned' LIMIT 1"}
            for kind,sql in queries.items():
                row=db.execute(sql).fetchone()
                assert row is not None,kind
                response=client.get(f'/api/cells/{row[0]}/lineage?interval={row[1]}&dataset=revised')
                assert response.status_code==200,response.text
                result=response.json()
                if kind in ('inserted_by_late_feed','replaced_by_higher_ingest_seq','indirectly_affected'):
                    assert result['comparison']['change_type']==kind
                if result['reading']:
                    assert result['traffic_matches_stored'] is True
                report['lineage_examples'][kind]={"cell_id":row[0],"interval":row[1],"change_type":result['comparison']['change_type'],
                    "traffic_bytes":result['calculated_traffic_bytes'],"state":result['state']}
        assert client.get('/api/change-request').json()['assessment_answers']['A7']==client.get('/api/summary?dataset=revised').json()['unplanned_incidents']
    assert before==[sha256(p) for p in (baseline,revised)]
    report['read_only']=True
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revised',type=Path,default=OUTPUT/'phase4-verified/nightwatch.db')
    result=check(revised=parser.parse_args().revised)
    (OUTPUT/'advanced_verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))
