"""Additive read-only endpoints; the selected dataset dependency remains authoritative."""
import sqlite3
from typing import Literal
from fastapi import Depends, Query
from backend.database import read_database
from backend.investigation import forensics,lineage,compare_lineage,simulate_incidents
from backend.advanced_schemas import IncidentForensics,Lineage,IncidentSimulation


def register_advanced(app,connection):
    @app.get('/api/incidents/{incident_id}/forensics',response_model=IncidentForensics)
    def incident_forensics(incident_id:str,dataset:Literal['baseline','revised']=Query('baseline'),
                           padding_intervals:int=Query(6,ge=0,le=12),db=Depends(connection)):
        return forensics(db,incident_id,dataset,padding_intervals)

    @app.get('/api/cells/{cell_id}/lineage',response_model=Lineage)
    def reading_lineage(cell_id:str,interval:int=Query(288,ge=0,lt=576),
                        dataset:Literal['baseline','revised']=Query('baseline'),db=Depends(connection)):
        result=lineage(db,cell_id,interval,dataset)
        try:
            # Pin the selected publication used for both arithmetic and comparison;
            # do not reopen it and accidentally compare against a later generation.
            other_path=app.state.revised_database if dataset=='baseline' else app.state.database
            with read_database(other_path) as other:
                result['comparison']=compare_lineage(db,other,cell_id,interval) if dataset=='baseline' else compare_lineage(other,db,cell_id,interval)
        except (sqlite3.Error,OSError):
            result['comparison']={"status":"unavailable","change_type":None,"baseline":None,"revised":None,
                                  "baseline_predecessor":None,"revised_predecessor":None,
                                  "predecessor_counter_or_position_changed":None,
                                  "note":"Both dataset versions are required for retained-winner comparison."}
        return result

    @app.get('/api/simulations/incidents',response_model=IncidentSimulation)
    def incident_simulation(dataset:Literal['baseline','revised']=Query('baseline'),
                            min_intervals:int=Query(4,ge=1,le=12),db=Depends(connection)):
        return simulate_incidents(db,dataset,min_intervals)
