"""Generate/check PR 1 schemas. Run from complete checkout or use the handoff verifier."""
import argparse,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from markov_doc_tools import generate
from app.domain.contract.requirements import CommercialContractClause,RequirementNode,RequirementLink,RequirementGraph
from app.domain.contract.markov_path import MarkovChain,MarkovTransitionEdge
from app.application.simulation.markov_evaluator import PathFulfillmentProjection
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--check',action='store_true');a=p.parse_args()
raise SystemExit(generate(ROOT,'contract_markov',(CommercialContractClause,RequirementNode,RequirementLink,RequirementGraph,MarkovChain,MarkovTransitionEdge,PathFulfillmentProjection),a.check))
