from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.auth import require_user
from app.services import simulator_control as ctl

router = APIRouter(prefix="/simulator-control", tags=["simulator-control"], dependencies=[Depends(require_user)])


class ObdStartBody(BaseModel):
    scenario: str = Field(default="normal")
    mode: str = Field(default="idle")
    diesel: bool = False
    device_id: str = Field(default="OBD-DASH-01", min_length=1, max_length=64)
    extra_dtc: list[str] = Field(default_factory=list)
    interval_s: float = Field(default=1.0, ge=0.2, le=5.0)
    seed: int = Field(default=1, ge=0, le=10_000_000)


class ObdUpdateBody(BaseModel):
    scenario: str | None = None
    mode: str | None = None
    diesel: bool | None = None
    extra_dtc: list[str] | None = None


class WokwiStartBody(BaseModel):
    mode: str = Field(default="idle")
    faults: list[str] = Field(default_factory=list)
    device_id: str = Field(default="WOKWI-DASH-01", min_length=1, max_length=64)
    interval_s: float = Field(default=0.5, ge=0.2, le=5.0)
    seed: int = Field(default=1, ge=0, le=10_000_000)


class WokwiUpdateBody(BaseModel):
    mode: str | None = None
    faults: list[str] | None = None
    clear_dtc: bool = False


@router.get("/status")
def status():
    return {"obd": ctl.obd_status(), "wokwi": ctl.wokwi_status(),
            "obd_scenarios": list(ctl.OBD_SCENARIOS), "obd_modes": list(ctl.OBD_MODES),
            "wokwi_modes": list(ctl.WOKWI_MODES), "wokwi_faults": list(ctl.WOKWI_FAULTS)}


@router.post("/obd/start")
def obd_start(body: ObdStartBody):
    return ctl.obd_start(scenario=body.scenario, mode=body.mode, diesel=body.diesel, device_id=body.device_id, extra_dtc=body.extra_dtc, interval_s=body.interval_s, seed=body.seed)


@router.post("/obd/update")
def obd_update(body: ObdUpdateBody):
    return ctl.obd_update(scenario=body.scenario, mode=body.mode, diesel=body.diesel, extra_dtc=body.extra_dtc)


@router.post("/obd/stop")
def obd_stop():
    return ctl.obd_stop()


@router.post("/wokwi/start")
def wokwi_start(body: WokwiStartBody):
    return ctl.wokwi_start(mode=body.mode, faults=body.faults, device_id=body.device_id, interval_s=body.interval_s, seed=body.seed)


@router.post("/wokwi/update")
def wokwi_update(body: WokwiUpdateBody):
    return ctl.wokwi_update(mode=body.mode, faults=body.faults, clear_dtc=body.clear_dtc)


@router.post("/wokwi/stop")
def wokwi_stop():
    return ctl.wokwi_stop()
