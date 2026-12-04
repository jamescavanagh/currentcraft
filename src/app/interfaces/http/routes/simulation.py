"""Authenticated, read-only simulation routes. No persistence or adapter access."""
from fastapi import APIRouter,Depends,HTTPException,Request,Response,Query
from starlette.concurrency import run_in_threadpool
from app.domain.contract.markov_path import MarkovValidationError,SimulationBudgetExceeded
from app.application.simulation.dashboard_service import SnapshotReadError
from ..security import require_token
from ..schemas import ErrorResponse
from ..simulation_schemas import ContractPathsRequest,DashboardAssessment,FulfillmentSummary

router=APIRouter(tags=['simulations'],dependencies=[Depends(require_token)],
    responses={c:{'model':ErrorResponse} for c in (401,404,422,500,503)})


def _service(request: Request,response: Response):
    response.headers['Cache-Control']='no-store'
    service=getattr(request.app.state.container,'simulation_service',None)
    if service is None:raise HTTPException(status_code=503)
    return service


@router.post('/simulations/contract-paths',response_model=DashboardAssessment)
async def contract_paths(body: ContractPathsRequest,service=Depends(_service)):
    try:
        return await run_in_threadpool(service.evaluate,body.contract_id,body.clause_ids,body.candidate_policies,body.budget)
    except LookupError:raise HTTPException(status_code=404) from None
    except (SimulationBudgetExceeded,MarkovValidationError,SnapshotReadError):raise HTTPException(status_code=503) from None
    except ValueError:raise HTTPException(status_code=422) from None


@router.get('/simulations/contracts/{contract_id}/fulfillment-summary',response_model=FulfillmentSummary)
async def fulfillment_summary(contract_id: str,horizon: int=Query(default=12,ge=1,le=120),service=Depends(_service)):
    try:
        return await run_in_threadpool(service.summary,contract_id,horizon)
    except LookupError:raise HTTPException(status_code=404) from None
    except (SimulationBudgetExceeded,MarkovValidationError,SnapshotReadError):raise HTTPException(status_code=503) from None
    except ValueError:raise HTTPException(status_code=422) from None
