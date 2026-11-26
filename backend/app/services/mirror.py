"""Best-effort Firestore mirror, written ONLY by the backend (Admin SDK).

The SQL database stays the system of record. Mirrored documents deliberately contain no CIN (only the
masked form), no registration-card number and no VIN, and no raw sensor series (aggregates only), so
Firestore never holds large datasets or the most sensitive identifiers. A Firestore outage never breaks
a request: writes run after the response, and failures are logged without payloads.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import BackgroundTasks

from app.services.firebase import DocumentStore

log = logging.getLogger("app.mirror")


def mask_plate(plate: str) -> str:
    p = plate.strip()
    return "*" * max(0, len(p) - 3) + p[-3:]


def _safe_put(store: DocumentStore, collection: str, doc_id: str, data: dict[str, Any]) -> None:
    try:
        store.put(collection, doc_id, data)
    except Exception as e:  # noqa: BLE001 - mirror must never raise into the request
        log.warning("Firestore mirror write failed for %s/%s: %s", collection, doc_id, type(e).__name__)


class Mirror:
    def __init__(self, store: DocumentStore, background: BackgroundTasks) -> None:
        self.store, self.background = store, background

    @property
    def enabled(self) -> bool:
        return bool(getattr(self.store, "enabled", False))

    def _push(self, collection: str, doc_id: Any, data: dict[str, Any]) -> None:
        if self.enabled:
            self.background.add_task(_safe_put, self.store, collection, str(doc_id), data)

    def user(self, uid: str, rec: dict[str, Any]) -> None:
        self._push("users", uid, {
            "uid": uid, "email": rec.get("email"), "display_name": rec.get("display_name", ""), "role": rec.get("role"),
            "status": rec.get("status"), "updated_at": datetime.now(timezone.utc)})

    def customer(self, c) -> None:
        self._push("customers", c.id, {"owner_uid": c.owner_uid, "full_name": c.full_name, "cin_masked": f"****{c.cin_last4}",
                                       "is_demo": c.is_demo, "created_at": c.created_at})

    def vehicle(self, v) -> None:
        self._push("vehicles", v.id, {
            "owner_uid": v.owner_uid, "customer_id": v.customer_id, "brand": v.spec.brand, "model": v.spec.model,
            "fuel_type": v.spec.fuel_type, "displacement_cc": v.spec.displacement_cc, "year": v.manufacturing_year,
            "matricule_masked": mask_plate(v.matricule), "is_demo": v.is_demo, "created_at": v.created_at})

    def diagnostic(self, d) -> None:
        ai = d.ai_result or {}
        findings = [{"id": f.get("id"), "title": (f.get("title") or {}).get("fr"), "severity": f.get("severity"),
                     "components": f.get("component_ids", []),
                     "recommendations": [(r or {}).get("fr") for r in f.get("recommendations", [])][:5]} for f in ai.get("faults", [])]
        self._push("diagnostics", d.id, {
            "owner_uid": d.owner_uid, "performed_by": d.owner_name, "vehicle_id": d.vehicle_id, "customer_id": d.vehicle.customer_id,
            "status": d.status, "data_source": d.data_source, "scenario": d.scenario, "severity": d.severity, "fault_count": d.fault_count,
            "dtc_codes": d.dtc_codes, "sensor_summary": d.sensor_summary, "sample_count": len(d.samples),
            "ai": {"provider": ai.get("provider"), "mode": ai.get("mode"), "summary": (ai.get("summary") or {}).get("fr"), "findings": findings},
            "report_id": d.report.id if d.report else None, "report_reference": d.report.reference if d.report else None,
            "is_demo": d.is_demo, "created_at": d.created_at})

    def report(self, r, owner_uid: str | None) -> None:
        self._push("reports", r.id, {
            "owner_uid": owner_uid, "diagnostic_id": r.diagnostic_id, "reference": r.reference, "verification_code": r.verification_code,
            "pdf_sha256": r.pdf_sha256, "issued_by_uid": r.issued_by_uid, "issued_by_name": r.issued_by_name, "created_at": r.created_at})

    def activity(self, row) -> None:
        self._push("activity_logs", row.id, {"uid": row.uid, "actor_name": row.actor_name, "action": row.action,
                                             "entity_type": row.entity_type, "entity_id": row.entity_id, "created_at": row.created_at})
