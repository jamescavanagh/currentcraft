"""Generate/check PR 2 array-free utility schemas; depends on PR 1 generator helper."""
import argparse,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from markov_doc_tools import generate
from app.application.simulation.utility_contracts import SimulationBudget,ClauseScenario,CandidateActionPolicy,AgenticUtilityScore,UtilityReceipt,EscalationProposal
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--check',action='store_true');a=p.parse_args()
raise SystemExit(generate(ROOT,'agentic_utility',(SimulationBudget,ClauseScenario,CandidateActionPolicy,AgenticUtilityScore,UtilityReceipt,EscalationProposal),a.check))
