"""OBD-II (SAE J1979) PID decoding/encoding and DTC (de)coding. Pure functions, no I/O."""

# pid -> (backend key, n data bytes, decode(bytes)->float, encode(float)->bytes)
def _u16(b): return (b[0] << 8) | b[1]

PIDS = {
    0x04: ("engine_load_pct", 1, lambda b: b[0] * 100 / 255, lambda v: bytes([round(v * 255 / 100)])),
    0x05: ("coolant_temp_c", 1, lambda b: b[0] - 40, lambda v: bytes([round(v + 40)])),
    0x06: ("stft_pct", 1, lambda b: (b[0] - 128) * 100 / 128, lambda v: bytes([round(v * 128 / 100 + 128)])),
    0x07: ("ltft_pct", 1, lambda b: (b[0] - 128) * 100 / 128, lambda v: bytes([round(v * 128 / 100 + 128)])),
    0x0A: ("fuel_pressure_kpa", 1, lambda b: b[0] * 3, lambda v: bytes([round(v / 3)])),
    0x0B: ("map_kpa", 1, lambda b: b[0], lambda v: bytes([round(v)])),
    0x0C: ("rpm", 2, lambda b: _u16(b) / 4, lambda v: round(v * 4).to_bytes(2, "big")),
    0x0D: ("speed_kmh", 1, lambda b: b[0], lambda v: bytes([round(v)])),
    0x0F: ("iat_c", 1, lambda b: b[0] - 40, lambda v: bytes([round(v + 40)])),
    0x10: ("maf_gps", 2, lambda b: _u16(b) / 100, lambda v: round(v * 100).to_bytes(2, "big")),
    0x11: ("throttle_pct", 1, lambda b: b[0] * 100 / 255, lambda v: bytes([round(v * 255 / 100)])),
    0x14: ("o2_b1s1_v", 2, lambda b: b[0] / 200, lambda v: bytes([round(v * 200), 0xFF])),
    0x15: ("o2_b1s2_v", 2, lambda b: b[0] / 200, lambda v: bytes([round(v * 200), 0xFF])),
    0x23: ("fuel_pressure_kpa", 2, lambda b: _u16(b) * 10, lambda v: round(v / 10).to_bytes(2, "big")),
    0x42: ("battery_v", 2, lambda b: _u16(b) / 1000, lambda v: round(v * 1000).to_bytes(2, "big")),
}
PID_FUEL_STATUS = 0x03
PID_MONITOR_STATUS = 0x01
# PIDs the client polls (0x23 only used when 0x0A is not supported: diesel common rail)
POLL_ORDER = [0x0C, 0x0D, 0x05, 0x04, 0x11, 0x10, 0x0B, 0x0A, 0x23, 0x14, 0x15, 0x0F, 0x42, 0x06, 0x07, PID_FUEL_STATUS]


def supported_mask(pids: set[int], base: int) -> bytes:
    """4-byte 'PIDs supported' bitmap for the range base+1..base+0x20 (base = 0x00, 0x20, 0x40, ...). Bit 0 = base+0x20 (next range)."""
    v = 0
    for p in pids:
        if base < p <= base + 0x20:
            v |= 1 << (32 - (p - base))
    if any(p > base + 0x20 for p in pids):
        v |= 1
    return v.to_bytes(4, "big")


def parse_supported(base: int, mask: bytes) -> set[int]:
    v = int.from_bytes(mask, "big")
    return {base + i for i in range(1, 33) if v & (1 << (32 - i))}


def encode_dtc(code: str) -> bytes:
    code = code.upper()
    letter = "PCBU".index(code[0])
    first = (letter << 6) | (int(code[1], 16) << 4) | int(code[2], 16)
    return bytes([first, int(code[3:5], 16)])


def decode_dtc(b: bytes) -> str:
    return "PCBU"[b[0] >> 6] + f"{(b[0] >> 4) & 3:X}{b[0] & 15:X}{b[1]:02X}"
