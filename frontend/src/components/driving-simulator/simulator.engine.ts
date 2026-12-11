import type { ChartPoint, EngineStatus, FaultId, SimControls, SimEvent, SimPhase, SimSnapshot, SimTelemetry } from './simulator.types'

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v))
const lerp = (a: number, b: number, t: number) => a + (b - a) * t

function uid() { return Math.random().toString(36).slice(2, 9) }
function nowIso() { return new Date().toLocaleTimeString() }

export interface EngineState {
  phase: SimPhase
  controls: SimControls
  activeFaults: Set<FaultId>
  speedKmh: number
  rpm: number
  coolantTempC: number
  distanceM: number
  elapsedS: number
  events: SimEvent[]
  history: ChartPoint[]
  // internal
  _t: number
  _stall: number
  _throttleSignalStick: number | null
  _ectFaultValue: number
}

export function createEngine(): EngineState {
  return {
    phase: 'stopped',
    controls: { throttle: 0, brake: 0 },
    activeFaults: new Set(),
    speedKmh: 0,
    rpm: 0,
    coolantTempC: 45,
    distanceM: 0,
    elapsedS: 0,
    events: [{ id: uid(), at: nowIso(), message: 'Simulator ready.', level: 'info' }],
    history: [],
    _t: 0,
    _stall: 0,
    _throttleSignalStick: null,
    _ectFaultValue: 45,
  }
}

export function pushEvent(s: EngineState, message: string, level: SimEvent['level'] = 'info') {
  s.events = [{ id: uid(), at: nowIso(), message, level }, ...s.events].slice(0, 80)
}

export function startEngine(s: EngineState) {
  if (s.phase === 'running') return
  s.phase = 'running'
  if (s.rpm < 700) s.rpm = 850
  pushEvent(s, 'Engine started.', 'info')
}
export function stopEngine(s: EngineState) {
  s.phase = 'stopped'
  s.controls.throttle = 0
  s.controls.brake = 0
  pushEvent(s, 'Engine stopped.', 'info')
}
export function pauseEngine(s: EngineState) {
  if (s.phase === 'running') { s.phase = 'paused'; pushEvent(s, 'Simulation paused.', 'info') }
  else if (s.phase === 'paused') { s.phase = 'running'; pushEvent(s, 'Simulation resumed.', 'info') }
}
export function resetEngine(s: EngineState) {
  const fresh = createEngine()
  Object.assign(s, fresh, { activeFaults: new Set(), events: [{ id: uid(), at: nowIso(), message: 'Simulation reset.', level: 'info' }] })
}

export function setThrottle(s: EngineState, v: number) { s.controls.throttle = clamp(v, 0, 100) }
export function setBrake(s: EngineState, v: number) { s.controls.brake = clamp(v, 0, 100) }

export function toggleFault(s: EngineState, id: FaultId) {
  if (s.activeFaults.has(id)) {
    s.activeFaults.delete(id)
    if (id === 'P0120') s._throttleSignalStick = null
    pushEvent(s, `Fault ${id} cleared.`, 'info')
  } else {
    s.activeFaults.add(id)
    if (id === 'P0120') s._throttleSignalStick = s.controls.throttle
    const msg: Record<FaultId, string> = {
      P0300: 'Fault P0300 injected: engine misfire / unstable RPM.',
      P0171: 'Fault P0171 injected: lean mixture condition.',
      P0217: 'Fault P0217 injected: engine overheating condition.',
      P0115: 'Fault P0115 injected: coolant temperature sensor fault.',
      P0101: 'Fault P0101 injected: MAF sensor abnormal reading.',
      P0120: 'Fault P0120 injected: throttle position sensor fault.',
    }
    pushEvent(s, msg[id], 'warn')
  }
}

export function clearFaults(s: EngineState) {
  s.activeFaults.clear()
  s._throttleSignalStick = null
  pushEvent(s, 'All faults cleared.', 'info')
}

export function applyScenario(s: EngineState, faultIds: FaultId[], label: string) {
  s.activeFaults = new Set(faultIds)
  s._throttleSignalStick = faultIds.includes('P0120') ? s.controls.throttle : null
  pushEvent(s, `Scenario applied: ${label}.`, faultIds.length ? 'warn' : 'info')
}

export function computeTelemetry(s: EngineState): SimTelemetry {
  const faults = s.activeFaults
  const running = s.phase === 'running'
  const throttle = s.controls.throttle
  const brake = s.controls.brake
  const speed = s.speedKmh

  // throttle signal (P0120 makes it stuck/erratic)
  let throttleSignal = throttle
  if (faults.has('P0120')) {
    if (s._throttleSignalStick == null) s._throttleSignalStick = throttle
    // stuck with occasional jump
    const jump = Math.sin(s._t * 1.7) > 0.85 ? (Math.sin(s._t * 13) * 25) : 0
    throttleSignal = clamp(s._throttleSignalStick + jump, 0, 100)
  }

  // RPM
  let rpm = s.rpm
  if (faults.has('P0300') && running && rpm > 900) {
    rpm += Math.sin(s._t * 18) * 180 + Math.sin(s._t * 7.3) * 90
  }

  // engine load
  let load = running ? clamp(12 + (throttle * 0.55) + (rpm / 7000) * 25 + (brake > 10 ? -5 : 0), 0, 100) : 0
  if (faults.has('P0300')) load = clamp(load + Math.sin(s._t * 9) * 8, 0, 100)

  // coolant temp
  let coolant = s.coolantTempC
  if (faults.has('P0115')) {
    // implausible erratic signal
    coolant = 35 + Math.abs(Math.sin(s._t * 2.2)) * 95 + Math.sin(s._t * 11) * 18
  } else if (faults.has('P0217')) {
    // real overheat rises fast (handled in step too, but signal reflects it)
    coolant = s.coolantTempC
  }
  coolant = clamp(coolant, -20, 160)

  // MAF / MAP
  let maf = running ? clamp(2.5 + (rpm / 1000) * 3.2 * (0.6 + throttle / 160), 0.5, 180) : 0.3
  if (faults.has('P0101')) {
    // biased/erratic MAF
    maf = clamp(maf * 0.35 + Math.abs(Math.sin(s._t * 3.5)) * 18 + 4, 0.2, 220)
  }
  if (faults.has('P0171')) {
    maf = clamp(maf * 0.88, 0.2, 220) // lean-ish airflow/fuel indication
  }
  const map = running ? clamp(28 + load * 0.75 + (rpm / 7000) * 10, 15, 110) : 20

  // fuel pressure
  let fuelP = running ? 380 + load * 0.6 + Math.sin(s._t * 2) * 4 : 0
  if (faults.has('P0171')) fuelP = 330 + Math.sin(s._t * 2) * 3 // lower pressure contributes to lean

  // O2 sensors
  let o2a: number | null = null
  let o2b: number | null = null
  if (running) {
    if (faults.has('P0171')) {
      o2a = clamp(0.08 + Math.sin(s._t * 1.2) * 0.03 + 0.03, 0.01, 0.25)
      o2b = clamp(0.10 + Math.sin(s._t * 0.6) * 0.02, 0.01, 0.25)
    } else {
      o2a = clamp(0.45 + Math.sin(s._t * 4.5) * 0.35, 0.05, 0.95)
      o2b = clamp(0.55 + Math.sin(s._t * 1.2) * 0.08, 0.2, 0.85)
    }
    if (faults.has('P0300')) {
      o2a = clamp(o2a + Math.sin(s._t * 10) * 0.12, 0.01, 0.99)
    }
  }

  return {
    speedKmh: clamp(speed, 0, 220),
    rpm: clamp(rpm, 0, 7500),
    coolantTempC: coolant,
    engineLoadPct: clamp(load, 0, 100),
    throttlePct: clamp(throttleSignal, 0, 100),
    mafGps: +maf.toFixed(2),
    mapKpa: +map.toFixed(2),
    fuelPressureKpa: +fuelP.toFixed(1),
    o2B1s1V: o2a == null ? null : +o2a.toFixed(3),
    o2B1s2V: o2b == null ? null : +o2b.toFixed(3),
  }
}

export function statusOf(t: SimTelemetry, faults: Set<FaultId>): EngineStatus {
  if (t.coolantTempC > 115 || faults.has('P0300') && t.rpm > 1200 || t.coolantTempC < -10) return 'CRITICAL'
  if (t.coolantTempC > 105 || faults.size > 0) return 'WARNING'
  return 'NORMAL'
}

export function step(s: EngineState, dt: number) {
  s._t += dt
  if (s.phase !== 'running') {
    // coast down / cool down when stopped
    if (s.phase === 'stopped') {
      s.speedKmh = lerp(s.speedKmh, 0, Math.min(1, dt * 1.5))
      s.rpm = lerp(s.rpm, 0, Math.min(1, dt * 2.5))
      const ambientTarget = 35
      s.coolantTempC = lerp(s.coolantTempC, ambientTarget, Math.min(1, dt * 0.02))
    } else {
      // paused: hold
    }
    recordHistory(s)
    return
  }

  s.elapsedS += dt

  const throttle = s.controls.throttle / 100
  const brake = s.controls.brake / 100

  // acceleration model (simple but coherent)
  const maxSpeed = 180
  const accel = throttle * (18 - (s.speedKmh / maxSpeed) * 12) // m/s^2-ish scaled
  const brakeDecel = brake * 28
  const drag = 0.12 + (s.speedKmh * s.speedKmh) * 0.00035
  const rolling = 0.6
  let dv = (accel - brakeDecel - drag - rolling) * dt * 3.6 // to km/h
  // engine braking when no throttle
  if (throttle < 0.02 && s.speedKmh > 0) dv -= 2.2 * dt * 3.6
  s.speedKmh = clamp(s.speedKmh + dv, 0, 180)

  // RPM follows speed + throttle (automatic-ish single gear feel)
  const idle = 820
  const speedRpm = s.speedKmh * 32
  const throttleRpm = throttle * 2200
  let targetRpm = idle + speedRpm + throttleRpm
  if (s.speedKmh < 2 && throttle < 0.05) targetRpm = idle
  targetRpm = clamp(targetRpm, idle, 6800)
  // smooth rpm
  s.rpm = lerp(s.rpm, targetRpm, Math.min(1, dt * (throttle > 0.2 ? 3.5 : 2.0)))
  s.rpm = clamp(s.rpm, idle - 60, 7000)

  // distance
  s.distanceM += (s.speedKmh / 3.6) * dt

  // coolant thermal model
  let heatIn = 0.015 + (s.rpm / 7000) * 0.12 + (throttle * 0.08)
  let cooling = (s.speedKmh > 10 ? 0.06 : 0.025) + Math.max(0, (s.coolantTempC - 90)) * 0.003
  if (s.activeFaults.has('P0217')) { heatIn += 0.28; cooling *= 0.15 }
  if (!s.activeFaults.has('P0115')) {
    s.coolantTempC = clamp(s.coolantTempC + (heatIn - cooling) * dt * 8, 40, 135)
  } else {
    // real temp drifts mildly but signal is broken; keep an internal-ish base
    s.coolantTempC = clamp(s.coolantTempC + (0.01 - 0.01) * dt, 40, 110)
    s._ectFaultValue = 35 + Math.abs(Math.sin(s._t * 2.2)) * 95
  }

  recordHistory(s)
}

function recordHistory(s: EngineState) {
  // record ~5Hz
  const last = s.history[s.history.length - 1]
  if (last && s.elapsedS - last.t < 0.2) return
  const tel = computeTelemetry(s)
  const point: ChartPoint = { t: +s.elapsedS.toFixed(1), rpm: Math.round(tel.rpm), temp: +tel.coolantTempC.toFixed(1), speed: +tel.speedKmh.toFixed(1), load: +tel.engineLoadPct.toFixed(1) }
  s.history = [...s.history.slice(-240), point]
}

export function snapshot(s: EngineState): SimSnapshot {
  const telemetry = computeTelemetry(s)
  const status = statusOf(telemetry, s.activeFaults)
  const activeFaults = Array.from(s.activeFaults)
  return {
    phase: s.phase,
    controls: { ...s.controls },
    telemetry,
    activeFaults,
    status,
    dtcs: activeFaults,
    distanceM: s.distanceM,
    elapsedS: s.elapsedS,
  }
}
