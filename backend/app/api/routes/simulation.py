from fastapi import APIRouter, Query

from fastapi import Depends

from app.core.auth import require_user
from app.core.errors import AppError
from app.services import simulation

router = APIRouter(prefix="/simulation", tags=["simulation"], dependencies=[Depends(require_user)])


@router.get("/scenarios", summary="Available simulated operating conditions")
def scenarios():
    return [{"id": k, **v} for k, v in simulation.SCENARIOS.items()]


@router.get("/readings", summary="One simulated sensor snapshot (source is always 'simulated')")
def readings(scenario: str = "normal", seq: int = Query(default=0, ge=0, le=100000), fuel_type: str = "Petrol"):
    try:
        values = simulation.generate_sample(scenario, seq, fuel_type)
    except KeyError:
        raise AppError(404, "scenario_not_found", f"Unknown scenario '{scenario}'.") from None
    return {"source": "simulated", "scenario": scenario, "seq": seq, "readings": values}
