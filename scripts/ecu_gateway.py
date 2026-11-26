#!/usr/bin/env python3
"""AutoDiag Pro - ECU serial gateway.

Reads the JSON-Lines stream of the ESP32 Virtual ECU (Wokwi simulation, or any serial/TCP source) and forwards it to the backend.

Sources (--source):
  rfc2217://localhost:4000      Wokwi simulation exposed by wokwi.toml (rfc2217ServerPort = 4000)   [needs pyserial]
  COM5 | /dev/ttyUSB0           a serial port                                                       [needs pyserial]
  socket://host:port            raw TCP serial bridge                                               [needs pyserial]
  replay:path/to/file.jsonl     replay a recorded stream (also: '-' for stdin)                       [no dependency]

Example:  DEVICE_TOKEN=... python scripts/ecu_gateway.py --source rfc2217://localhost:4000 --backend http://localhost:8000
"""
import argparse
import sys
import time

from gateway_common import Sender, log, parse_ecu_line, resolve_token


def _line_source(spec: str, baud: int, speed: float):
    """Yield text lines. Serial sources reconnect forever; replay/stdin end at EOF."""
    if spec == "-" or spec.startswith("replay:"):
        fh = sys.stdin if spec == "-" else open(spec[7:], encoding="utf-8")
        try:
            for ln in fh:
                yield ln
                if speed > 0:
                    time.sleep(0.5 / speed)
        finally:
            if fh is not sys.stdin:
                fh.close()
        return
    try:
        import serial  # type: ignore
    except ImportError:
        sys.exit("pyserial is required for serial/RFC2217 sources: pip install -r scripts/requirements-gateway.txt")
    delay = 1.0
    while True:
        try:
            port = serial.serial_for_url(spec, baudrate=baud, timeout=1)
            log(f"connected to {spec}")
            delay = 1.0
            buf = b""
            while True:
                chunk = port.read(port.in_waiting or 1)
                if not chunk:
                    continue
                buf += chunk
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    yield raw.decode("utf-8", errors="replace")
        except (serial.SerialException, OSError) as e:
            log(f"source unavailable ({e}); retrying in {delay:.0f}s (is the Wokwi simulation running?)")
            time.sleep(delay)
            delay = min(delay * 2, 15)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="rfc2217://localhost:4000")
    ap.add_argument("--backend", default="http://localhost:8000")
    ap.add_argument("--token", help="device token (or env DEVICE_TOKEN)")
    ap.add_argument("--device-id", help="override the device id reported by the firmware")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--batch-size", type=int, default=10)
    ap.add_argument("--flush-s", type=float, default=2.0)
    ap.add_argument("--replay-speed", type=float, default=0, help="replay: lines per 0.5 s multiplier (0 = as fast as possible)")
    ap.add_argument("--echo", action="store_true", help="print the firmware's '#' text lines")
    a = ap.parse_args(argv)

    token = resolve_token(a.token)
    sender: Sender | None = None
    n_bad = 0
    try:
        for line in _line_source(a.source, a.baud, a.replay_speed):
            rec = parse_ecu_line(line)
            if rec is None:
                if line.startswith("#") and a.echo:
                    print(line.rstrip(), file=sys.stderr)
                elif line.strip().startswith("{"):
                    n_bad += 1
                continue
            if sender is None:
                sender = Sender(a.backend, token, a.device_id or rec["device_id"] or "ESP32-VECU-01", a.batch_size, a.flush_s)
                log(f"device '{sender.device_id}' -> {sender.url}")
            sender.add(rec)
            sender.maybe_flush()
    except KeyboardInterrupt:
        pass
    if sender:
        sender.maybe_flush(force=True)
        # give a restarting backend one more chance before exiting
        for _ in range(3):
            if not sender.queue:
                break
            time.sleep(1); sender._retry_at = 0; sender.maybe_flush(force=True)
        log(f"done: sent={sender.sent} dropped={sender.dropped} unsent={len(sender.queue)} malformed_lines={n_bad}")
        return 0 if not sender.queue else 1
    log(f"no valid sample received (malformed lines: {n_bad})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
