#!/usr/bin/env python3
"""AutoDiag Pro - OBD gateway (SIMULATION ONLY): reads live PIDs + DTCs from the software ELM327 emulator and pushes them to the backend.

  python scripts/elm327_emulator.py --scenario lean_mixture &
  python scripts/obd_gateway.py --port socket://127.0.0.1:35000 --device-id OBD-EMU-01

The server labels the data `obd_emulator` from the device TOKEN. No real adapter or vehicle is supported or claimed."""
import argparse
import sys
import time

from gateway_common import Sender, log, resolve_token
from obd.elm327 import Elm327, ObdError


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="socket://127.0.0.1:35000")
    ap.add_argument("--baud", type=int, default=38400)
    ap.add_argument("--backend", default="http://localhost:8000")
    ap.add_argument("--token", help="device token (or env DEVICE_TOKEN)")
    ap.add_argument("--device-id", required=True)
    ap.add_argument("--interval", type=float, default=1.0, help="seconds between polling rounds")
    ap.add_argument("--duration", type=float, default=0, help="stop after N seconds (0 = until Ctrl+C)")
    ap.add_argument("--fuel-type", default="", help="Petrol|Diesel (optional label)")
    ap.add_argument("--dtc-every", type=float, default=5.0, help="seconds between DTC reads")
    ap.add_argument("--clear-dtc-once", action="store_true", help="send mode 04 once at start (clears the emulator's stored DTCs)")
    a = ap.parse_args(argv)
    token = resolve_token(a.token)

    delay = 1.0
    elm = None
    while elm is None:
        try:
            elm = Elm327(a.port, a.baud)
            elm.connect()
        except ObdError as e:
            log(f"{e}; retrying in {delay:.0f}s")
            if elm:
                elm.close()
            elm = None
            if a.duration and delay > 8:
                return 2
            time.sleep(delay); delay = min(delay * 2, 15)
    log(f"adapter: {elm.id} | protocol: {elm.protocol} | PIDs: {len(elm.supported)} | {'EMULATOR (simulated data)' if elm.is_emulator else 'UNKNOWN ELM327 PEER (not an emulator!)'}")
    if a.clear_dtc_once:
        elm.clear_dtcs(); log("stored DTCs cleared (mode 04)")

    sender = Sender(a.backend, token, a.device_id)
    dtc, pending, mil, last_dtc = [], [], None, 0.0
    t0 = time.monotonic(); seq = 0
    try:
        while not a.duration or time.monotonic() - t0 < a.duration:
            t = time.monotonic()
            try:
                if t - last_dtc >= a.dtc_every or last_dtc == 0:
                    dtc, pending, (mil, _) = elm.stored_dtcs(), elm.pending_dtcs(), elm.monitor_status(); last_dtc = t
                s = elm.read_sample()
            except ObdError as e:
                log(f"read error: {e}")
                time.sleep(1.0)
                continue
            if s:
                s["seq"], s["uptime_ms"] = seq, int((t - t0) * 1000); seq += 1
                from datetime import datetime, timezone
                s["received_at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                sender.add({"sample": s, "dtc": dtc, "pending_dtc": pending, "mil": mil, "fuel_type": a.fuel_type or None,
                            "profile": ("emulator: " if elm.is_emulator else "") + elm.id[:45], "state": "running", "ground_truth": None})
                sender.maybe_flush()
            time.sleep(max(0.0, a.interval - (time.monotonic() - t)))
    except KeyboardInterrupt:
        pass
    sender.maybe_flush(force=True)
    elm.close()
    log(f"done: sent={sender.sent} dropped={sender.dropped} unsent={len(sender.queue)}")
    return 0 if not sender.queue else 1


if __name__ == "__main__":
    sys.exit(main())
