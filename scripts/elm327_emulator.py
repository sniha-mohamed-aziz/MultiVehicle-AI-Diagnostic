#!/usr/bin/env python3
"""Run the software ELM327 emulator on a TCP port.  SIMULATION ONLY - not a vehicle, not an adapter.

  python scripts/elm327_emulator.py --scenario lean_mixture --dtc P0420
  python scripts/obd_gateway.py --port socket://127.0.0.1:35000 --device-id OBD-EMU-01
"""
import argparse
import sys
import time

from obd.emulator import ELM_ID, Elm327State, EmulatorServer
from obd.vehicle_sim import VehicleSim


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=35000)
    ap.add_argument("--scenario", default="normal", choices=["normal", "overheating", "lean_mixture", "rough_idle"])
    ap.add_argument("--mode", default="idle", choices=["idle", "cruise"])
    ap.add_argument("--diesel", action="store_true")
    ap.add_argument("--dtc", default="", help="extra stored DTCs, comma separated (e.g. P0420,P0101)")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    sim = VehicleSim(a.scenario, a.diesel, a.seed, [c.strip().upper() for c in a.dtc.split(",") if c.strip()], a.mode)
    srv = EmulatorServer((a.host, a.port), Elm327State(sim))
    print(f"{ELM_ID} listening on socket://{a.host}:{srv.server_address[1]}  scenario={a.scenario} dtc={sim.stored}  (SIMULATION)", file=sys.stderr)
    srv.start_background()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
