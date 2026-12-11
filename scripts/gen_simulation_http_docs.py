"""Generate/check DTO schemas only. This does NOT regenerate or replace full OpenAPI."""
import argparse,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from markov_doc_tools import generate
from app.application.simulation.dashboard_service import ContractSnapshot,DashboardAssessment,FulfillmentSummary
from app.interfaces.http.simulation_schemas import ContractPathsRequest
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--check',action='store_true');a=p.parse_args()
raise SystemExit(generate(ROOT,'simulation_http',(ContractSnapshot,DashboardAssessment,FulfillmentSummary,ContractPathsRequest),a.check))
