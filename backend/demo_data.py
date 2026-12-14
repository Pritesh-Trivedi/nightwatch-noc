"""Generate invented deterministic telemetry and build both demo publications."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from backend.config import timestamp,ROOT,OUTPUT
from backend.pipeline.cleaning import KPI_FIELDS
from backend.pipeline.reader import CELL_FIELDS, MAINTENANCE_FIELDS
from backend.pipeline.runner import run_pipeline
from backend.apply_change_request import apply_change


def write(path,fields,rows):
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader();writer.writerows(rows)


def build_demo(destination):
    destination=Path(destination).resolve()
    # Explicit destination required; never default to assessment data/output paths.
    protected=(ROOT.resolve(),(ROOT/'data').resolve(),OUTPUT.resolve(),
               (OUTPUT/'baseline').resolve(),(OUTPUT/'change-request').resolve())
    if any(destination==p or p.is_relative_to(destination) for p in protected):
        raise ValueError('Use a separate demonstration directory; assessment paths are protected')
    if destination.is_relative_to((ROOT/'data').resolve()) or destination.is_relative_to((OUTPUT/'baseline').resolve()) or destination.is_relative_to((OUTPUT/'change-request').resolve()):
        raise ValueError('Demonstration output must not be inside assessment data or protected results')
    destination.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='synthetic-',dir=destination) as temp:
        source=Path(temp)
        cells=[]
        for site in range(1,17):
            for sector in range(1,4):
                cells.append(dict(zip(CELL_FIELDS,(f'DEMO{site:04d}-{sector}',f'DEMO{site:04d}',
                    f'CL-{(site-1)%4+1:02d}',('ALPHA','BRAVO','CHARLIE')[sector-1],
                    (700,1800,2300)[sector-1],'decommissioned' if site==16 and sector==3 else 'active',
                    timestamp(480) if site==16 and sector==3 else ''))))
        write(source/'cells.csv',CELL_FIELDS,cells)
        write(source/'maintenance.csv',MAINTENANCE_FIELDS,[dict(zip(MAINTENANCE_FIELDS,
            ('DEMO-CHANGE-01','DEMO0001','Synthetic maintenance','2026-12-07 10:00','2026-12-07 11:00')))])
        late=[]
        def readings():
            counters={c['cell_id']:10_000_000 for c in cells}
            seq=0
            for interval in range(576):
                for index,cell in enumerate(cells):
                    if cell['decommissioned_at'] and interval>=480:continue
                    seq+=1
                    # Site-wide planned and unplanned outages, plus a two-slot event.
                    down=(cell['site_id']=='DEMO0001' and 55<=interval<61 or
                          cell['site_id']=='DEMO0003' and 350<=interval<356 or
                          cell['cell_id']=='DEMO0005-1' and 140<=interval<142)
                    sleeping=cell['cell_id']=='DEMO0008-2' and 360<=interval<384
                    amount=0 if down or sleeping else (2_000_000+(interval%288)*13000+index*21000)
                    if interval==220 and index==4:counters[cell['cell_id']]=0
                    counters[cell['cell_id']]+=amount
                    prb=0 if down else 8+(interval%144)/3+(index%5)
                    if cell['vendor']=='CHARLIE':prb/=100
                    row=dict(zip(KPI_FIELDS,(seq,timestamp(interval),cell['cell_id'],counters[cell['cell_id']],
                        round(prb,4),0 if down else 5+index%20,0,20,0 if down else 300)))
                    if interval==100 and index<3:
                        late.append({**row,'ingest_seq':1_000_000+seq});continue
                    if interval==200 and index==6:
                        late.append({**row,'ingest_seq':1_000_000+seq,'avail_sec':0})
                    if interval%97==0 and index==10:continue
                    yield row
                    if interval==90 and index==0:
                        yield {**row,'ingest_seq':seq+500_000}
        write(source/'kpi_5min.csv',KPI_FIELDS,readings())
        write(source/'kpi_late.csv',KPI_FIELDS,late)
        baseline=destination/'baseline/nightwatch.db'
        run_pipeline(source,baseline,workers=1,artifacts=False,verbose=False)
        apply_change(source/'kpi_late.csv',baseline,destination/'revised')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination',type=Path,required=True)
    build_demo(parser.parse_args().destination)
