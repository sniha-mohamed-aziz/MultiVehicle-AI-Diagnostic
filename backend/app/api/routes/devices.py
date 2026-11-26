from fastapi import APIRouter, Depends, Header, Query, status

from app.api.dependencies import DB, CurrentUser, MirrorDep, Writer
from app.core.errors import AppError
from app.schemas.ai import SENSOR_PARAMS, SensorSample
from app.schemas.device import DeviceSamples, DeviceStatus, FromDeviceRequest, IngestAck, IngestBatch
from app.schemas.diagnostic import DiagnosticCreate, DiagnosticOut
from app.services import audit, devices
from app.services import diagnostics as svc

# Machine-to-machine: authenticated by X-Device-Token only (never by user credentials, never from the browser).
ingest_router = APIRouter(prefix="/ingest", tags=["device-ingest"])
# User-facing: normal user auth.
router = APIRouter(prefix="/devices", tags=["devices"])
from_device_router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])

def _device_identity(x_device_token: str | None = Header(default=None)) -> tuple[str, str]:
    # A dependency, so the token is checked BEFORE the body is validated (unauthenticated callers learn nothing about the schema).
    return devices.authenticate(x_device_token)


_SOURCE_OF_KIND = {"wokwi": "wokwi", "obd_emulator": "obd_emulator"}


@ingest_router.post("/samples", response_model=IngestAck, status_code=status.HTTP_202_ACCEPTED,
                    summary="Push a batch of samples from a gateway (Wokwi ECU / OBD emulator / ELM327)")
def ingest_samples(batch: IngestBatch, ident: tuple[str, str] = Depends(_device_identity)):
    name, kind = ident
    accepted, buffered = devices.ingest(name, kind, batch)
    return IngestAck(device_id=batch.device_id, kind=kind, accepted=accepted, buffered=buffered)  # type: ignore[arg-type]


@router.get("/", response_model=list[DeviceStatus], summary="Devices that have streamed data since the server started")
def list_devices(_: CurrentUser):
    return devices.list_devices()


@router.get("/{device_id}", response_model=DeviceStatus, summary="Live status and latest reading of one device")
def device(device_id: str, _: CurrentUser):
    return devices.device_status(device_id)


@router.get("/{device_id}/samples", response_model=DeviceSamples, summary="Most recent buffered samples")
def device_samples(device_id: str, _: CurrentUser, limit: int = Query(default=60, ge=1, le=600)):
    d, items = devices.recent(device_id, limit)
    return DeviceSamples(device_id=device_id, kind=d.kind, samples=items, dtc=d.dtc, ground_truth=d.ground_truth)  # type: ignore[arg-type]


@from_device_router.post("/from-device", response_model=DiagnosticOut, status_code=status.HTTP_201_CREATED,
                         summary="Run a diagnostic on the most recent window of a device's stream")
def diagnostic_from_device(payload: FromDeviceRequest, db: DB, user: Writer, mirror: MirrorDep):
    dev, items = devices.recent(payload.device_id, payload.window, payload.max_age_s)
    if len(items) < 5:
        raise AppError(409, "not_enough_samples", f"Only {len(items)} sample(s) buffered for '{payload.device_id}'; at least 5 are required.")
    keys = set(SENSOR_PARAMS)
    samples = [SensorSample(**{k: v for k, v in s.model_dump().items() if k in keys}) for s in items]
    source = _SOURCE_OF_KIND[dev.kind]
    data = DiagnosticCreate(vehicle_id=payload.vehicle_id, data_source=source, scenario=None, samples=samples[-600:],
                            dtc_codes=list(dev.dtc))  # type: ignore[arg-type]
    d = svc.run_diagnostic(db, data, user=user, trusted_source=True)
    audit.record(db, mirror, user, "diagnostic.create", "diagnostic", d.id)
    mirror.diagnostic(d)
    return svc.to_diagnostic_out(d)
