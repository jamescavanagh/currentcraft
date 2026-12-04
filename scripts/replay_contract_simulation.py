"""Offline synthetic snapshot -> NumPy utility replay. This is not an HTTP test or staging command."""
from pathlib import Path
import argparse
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from app.application.simulation.dashboard_service import ContractSnapshot,SimulationDashboardService
from app.application.simulation.agentic_evaluator import AgenticUtilityEvaluator
from app.infrastructure.simulation.numpy_markov_solver import NumpyMarkovSolver
from app.infrastructure.simulation.snapshot_store import PinnedSnapshotProvider,SnapshotAsset
from app.interfaces.http.simulation_schemas import ContractPathsRequest


def read_bounded(path,limit):
    with path.open('rb') as stream:
        data=stream.read(limit+1)
    if len(data)>limit:raise ValueError('input byte limit exceeded')
    return data


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--snapshot',type=Path,required=True)
    ap.add_argument('--sha256',required=True,help='Previously trusted artifact hash, NOT computed from unchecked input on behalf of the caller.')
    ap.add_argument('--request',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True,help='New report file; existing files are never overwritten.')
    args=ap.parse_args()
    try:
        raw=read_bounded(args.snapshot,1_048_576)
        provider=PinnedSnapshotProvider((SnapshotAsset(raw,args.sha256),),
            decode=ContractSnapshot.model_validate_json,identity=lambda s:s.contract_id)
        request=ContractPathsRequest.model_validate_json(read_bounded(args.request,2_097_152))
        solver=NumpyMarkovSolver();service=SimulationDashboardService(provider,AgenticUtilityEvaluator(solver),solver)
        result=service.evaluate(request.contract_id,request.clause_ids,request.candidate_policies,request.budget)
        report={'execution':'offline_numpy_not_http','snapshot_artifact_sha256':provider.artifact_digest(request.contract_id),
                'assessment':result.model_dump(mode='json'),'persisted':False,'events_emitted':False}
        # Write only after all validation/evaluation succeeds and refuse replacement.
        with args.output.open('x',encoding='utf-8') as out:
            json.dump(report,out,sort_keys=True,indent=2);out.write('\n')
    except Exception:
        print('Replay failed: invalid input, artifact mismatch, unavailable output, or evaluation error.',file=sys.stderr)
        return 1
    print('PASS: offline NumPy replay; no HTTP, persistence, outbox event or execution authority.')
    return 0


if __name__=='__main__':raise SystemExit(main())
