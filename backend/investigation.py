"""Read-only investigation helpers using retained readings and authoritative rules."""
from collections import Counter
from statistics import mean
from time import perf_counter
from fastapi import HTTPException
from backend.config import INTERVALS, START, VENDOR_MULTIPLIERS, parse_utc, timestamp
from backend.database import document
from backend.pipeline.cleaning import normalize_prb
from backend.pipeline.traffic import traffic_delta
from backend.pipeline.incidents import cell_incidents, merge_site_incidents, classify, ist_to_utc, active_at


def interval_bound(ts):
    return int((parse_utc(ts)-START).total_seconds()//300)


def require_cell(db, cell_id):
    row = db.execute("SELECT * FROM cells WHERE cell_id=?", (cell_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Unknown cell ID")
    return dict(row)


def reading_at(db, cell_id, interval):
    row = db.execute("SELECT * FROM readings WHERE cell_id=? AND interval=?", (cell_id,interval)).fetchone()
    return dict(row) if row else None


def predecessor(db, cell_id, interval):
    row = db.execute("SELECT * FROM readings WHERE cell_id=? AND interval<? ORDER BY interval DESC LIMIT 1", (cell_id,interval)).fetchone()
    return dict(row) if row else None


def source_record(row):
    if row is None:
        return None
    return {k:row[k] for k in ("interval","ts","ingest_seq","dl_bytes_total","prb_raw","avail_sec","rrc_conn",
                               "drop_calls","call_attempts","traffic_bytes","counter_reset","contiguous")}


def lineage(db, cell_id, interval, dataset):
    cell = require_cell(db,cell_id)
    row,previous = reading_at(db,cell_id,interval),predecessor(db,cell_id,interval)
    state = db.execute("SELECT state FROM states WHERE cell_id=? AND interval=?",(cell_id,interval)).fetchone()
    calculated,reset = (None,None) if row is None else traffic_delta(
        previous["dl_bytes_total"] if previous else None,row["dl_bytes_total"])
    consecutive = None if row is None else bool(previous and previous["interval"]==interval-1)
    first = None if row is None else previous is None
    if row is None:
        explanation = "No retained reading: measurements and traffic are unavailable; missing does not mean down."
        if state and state[0]=="decommissioned":
            explanation = "Expected silence from the metadata decommissioning timestamp; no traffic is invented."
    elif first:
        explanation = "First available chronological reading contributes zero bytes; its cumulative counter is not interval traffic."
    elif reset:
        explanation = f"Counter decreased from {previous['dl_bytes_total']} to {row['dl_bytes_total']}; reset rule contributes the current {calculated} bytes."
    else:
        explanation = f"{row['dl_bytes_total']} - {previous['dl_bytes_total']} = {calculated} bytes."
    if row is not None and previous and not consecutive:
        explanation += " Uses the previous available reading across a gap; the delta is attributed here without interpolation."
    return {"dataset":dataset,"cell":cell,"interval":interval,"ts":timestamp(interval),
            "reading":source_record(row),"previous_reading":source_record(previous),
            "calculated_traffic_bytes":calculated,"calculated_traffic_gb":None if calculated is None else calculated/1e9,
            "counter_reset":reset,"consecutive_reading":consecutive,"first_reading":first,
            "traffic_matches_stored":None if row is None else calculated==row['traffic_bytes'],
            "vendor_multiplier":VENDOR_MULTIPLIERS[cell['vendor']],
            "normalized_prb_pct":None if row is None else normalize_prb(row['prb_raw'],cell['vendor']),
            "state":state[0] if state else None,"explanation":explanation,
            "discarded_duplicates_available":False,"discarded_duplicate_records":None}


def compare_lineage(baseline, revised, cell_id, interval):
    a,b=reading_at(baseline,cell_id,interval),reading_at(revised,cell_id,interval)
    pa,pb=predecessor(baseline,cell_id,interval),predecessor(revised,cell_id,interval)
    predecessor_changed = ((pa['interval'],pa['dl_bytes_total']) if pa else None)!=((pb['interval'],pb['dl_bytes_total']) if pb else None)
    if a is None and b is not None:
        kind="inserted_by_late_feed"
    elif a is not None and b is not None and b['ingest_seq']>a['ingest_seq']:
        kind="replaced_by_higher_ingest_seq"
    elif a is None and b is None:
        kind="missing_in_both"
    elif a is not None and b is not None:
        derived=("traffic_bytes","counter_reset","contiguous")
        source_keys=('ingest_seq','dl_bytes_total','prb_raw','rrc_conn','avail_sec','drop_calls','call_attempts')
        if any(a[k]!=b[k] for k in source_keys):
            kind='unavailable'
        elif any(a[k]!=b[k] for k in derived):
            kind='indirectly_affected' if predecessor_changed else 'unavailable'
        else:
            kind='unchanged'
    else:
        kind="unavailable"
    return {"status":"available","change_type":kind,"baseline":source_record(a),"revised":source_record(b),
            "baseline_predecessor":source_record(pa),"revised_predecessor":source_record(pb),
            "predecessor_counter_or_position_changed":predecessor_changed,
            "note":"Only retained winners are compared. Older discarded duplicates and collector arrival timestamps are not available."}


def simulate_incidents(db, dataset, minimum):
    began=perf_counter()
    cells={r['cell_id']:dict(r) for r in db.execute('SELECT * FROM cells ORDER BY cell_id')}
    maintenance=[dict(r) for r in db.execute('SELECT * FROM maintenance')]
    candidates=[]
    for cell_id,cell in cells.items():
        rows=[dict(r) for r in db.execute('SELECT * FROM readings WHERE cell_id=? ORDER BY interval',(cell_id,))]
        candidates.extend(cell_incidents(cell,rows,minimum))
    incidents=[]
    for run in merge_site_incidents(candidates):
        classification,ticket=classify(run,maintenance)
        incidents.append({"site_id":run['site_id'],"start_ts":timestamp(run['start']),"end_ts":timestamp(run['end']),
                          "duration_minutes":(run['end']-run['start'])*5,"affected_cells":run['affected_cells'],
                          "classification":classification,"maintenance_ticket":ticket})
    official=document(db,'incidents')
    counts=Counter(r['classification'] for r in incidents)
    original=Counter(r['classification'] for r in official)
    return {"dataset":dataset,"unofficial":True,"min_intervals":minimum,"minimum_duration_minutes":minimum*5,
            "official_min_intervals":document(db,'rules')['min_down_intervals'],
            "planned_incidents":counts['planned'],"unplanned_incidents":counts['unplanned'],"total_incidents":len(incidents),
            "total_incident_duration_minutes":sum(r['duration_minutes'] for r in incidents),
            "duration_semantics":"Sum of merged site-incident minutes; overlapping incidents at different sites count separately.",
            "affected_sites":sorted({r['site_id'] for r in incidents}),
            "affected_cells":sorted({c for r in incidents for c in r['affected_cells']}),
            "difference_from_official":{"planned_incidents":counts['planned']-original['planned'],
                "unplanned_incidents":counts['unplanned']-original['unplanned'],"total_incidents":len(incidents)-len(official)},
            "incidents":incidents,"elapsed_seconds":perf_counter()-began}


def phase_metrics(rows,start,end):
    selected=[r for r in rows if start<=r['interval']<end]
    observed=[r for r in selected if r['avail_sec'] is not None]
    total=sum(r['traffic_bytes'] for r in observed) if observed else None
    return {"expected_intervals":end-start,"observed_intervals":len(observed),
            "missing_intervals":sum(r['state']=='missing' for r in selected),
            "decommissioned_intervals":sum(r['state']=='decommissioned' for r in selected),
            "traffic_bytes":total,"traffic_gb":None if total is None else total/1e9,
            "mean_prb_pct":mean(r['prb_pct'] for r in observed if r['prb_pct'] is not None)
                           if any(r['prb_pct'] is not None for r in observed) else None,
            "mean_rrc_conn":mean(r['rrc_conn'] for r in observed) if observed else None}


def forensics(db,incident_id,dataset,padding):
    incident=next((r for r in document(db,'incidents') if r['incident_id']==incident_id),None)
    if incident is None:
        raise HTTPException(404,'Unknown incident ID for selected dataset')
    start,end=interval_bound(incident['start_ts']),interval_bound(incident['end_ts'])
    lower,upper=max(0,start-padding),min(INTERVALS,end+padding)
    minimum=document(db,'rules')['min_down_intervals']
    sectors=[]
    failure_starts,recoveries=[],[]
    for item in db.execute('SELECT * FROM cells WHERE site_id=? ORDER BY cell_id',(incident['site_id'],)):
        cell=dict(item)
        history=[dict(r) for r in db.execute('SELECT * FROM readings WHERE cell_id=? ORDER BY interval',(cell['cell_id'],))]
        by_interval={r['interval']:r for r in history}
        timeline=[dict(r) for r in db.execute('''
            SELECT s.interval,i.ts,s.state,r.avail_sec,r.traffic_bytes,r.traffic_bytes/1e9 traffic_gb,r.prb_pct,r.rrc_conn
            FROM states s JOIN intervals i USING(interval)
            LEFT JOIN readings r ON r.cell_id=s.cell_id AND r.interval=s.interval
            WHERE s.cell_id=? AND s.interval>=? AND s.interval<? ORDER BY s.interval
        ''',(cell['cell_id'],lower,upper))]
        outages=[]
        for run in cell_incidents(cell,history,1):
            if run['start']>=upper or run['end']<=lower:
                continue
            immediate=by_interval.get(run['end'])
            recovered=bool(immediate and immediate['avail_sec']>0 and active_at(cell,run['end']))
            next_available=next((r for r in history if r['interval']>=run['end'] and r['avail_sec']>0 and active_at(cell,r['interval'])),None)
            overlap=run['start']<end and start<run['end']
            qualifies=run['end']-run['start']>=minimum
            outage={"start_ts":timestamp(run['start']),"end_ts":timestamp(run['end']),
                    "last_down_ts":timestamp(run['end']-1),"duration_minutes":(run['end']-run['start'])*5,
                    "qualifies_official_rule":qualifies,"overlaps_incident":overlap,
                    "recovery_observed":recovered,"recovery_ts":timestamp(run['end']) if recovered else None,
                    "first_available_ts":next_available['ts'] if next_available else None,
                    "recovery_uncertain":not recovered}
            outages.append(outage)
        related=[o for o in outages if o['qualifies_official_rule'] and o['overlaps_incident']]
        if cell['cell_id'] in incident['affected_cells']:
            failure_starts.append(related[0]['start_ts'] if related else None)
            recoveries.append(related[-1]['recovery_ts'] if related else None)
        sectors.append({"cell":cell,"affected_by_incident":cell['cell_id'] in incident['affected_cells'],
                        "timeline":timeline,"outages":outages,"traffic":{
                            "before":phase_metrics(timeline,lower,start),"during":phase_metrics(timeline,start,end),
                            "after":phase_metrics(timeline,end,upper)}})
    windows=[]
    for item in db.execute('SELECT * FROM maintenance WHERE site_id=? ORDER BY ticket',(incident['site_id'],)):
        w=dict(item)
        a,b=ist_to_utc(w['start_ist']),ist_to_utc(w['end_ist'])
        overlap=max(0,(min(b,parse_utc(incident['end_ts']))-max(a,parse_utc(incident['start_ts']))).total_seconds()/60)
        windows.append({**w,"start_utc":a.isoformat().replace('+00:00','Z'),"end_utc":b.isoformat().replace('+00:00','Z'),
                        "overlap_minutes":overlap,"fully_contains_incident":a<=parse_utc(incident['start_ts']) and parse_utc(incident['end_ts'])<=b,
                        "is_classification_ticket":w['ticket']==incident['maintenance_ticket']})
    n=len(incident['affected_cells'])
    simultaneous=lambda values: None if len(values)<2 or any(v is None for v in values) else len(set(values))==1
    return {"dataset":dataset,"incident":incident,"window":{"start_interval":lower,"end_interval_exclusive":upper,
            "start_ts":timestamp(lower),"end_ts":timestamp(upper),"padding_intervals":padding},
            "sectors":sectors,"maintenance_windows":windows,
            "observed_pattern":{"sector_coverage":"sector_specific" if n==1 else "site_wide" if n==len(sectors) else "multi_sector",
                "affected_sector_count":n,"site_sector_count":len(sectors),
                "simultaneous_failure":simultaneous(failure_starts),"simultaneous_recovery":simultaneous(recoveries)},
            "uncertainty":{"missing_readings":sum(r['state']=='missing' for s in sectors for r in s['timeline']),
                "recovery_uncertain_runs":sum(o['recovery_uncertain'] for s in sectors for o in s['outages']),
                "traffic_attribution":"Deltas across gaps are attributed to the next observed reading; phase totals may span an earlier missing slot."},
            "inference":{"basis":"Sector coverage and observed timing only; simultaneous means the same five-minute slot.",
                         "physical_root_cause":None,"physical_root_cause_available":False}}
