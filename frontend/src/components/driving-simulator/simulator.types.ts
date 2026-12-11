import type { SensorSample } from '@/types/api'

export type EngineStatus = 'NORMAL' | 'WARNING' | 'CRITICAL'
export type SimPhase = 'stopped' | 'running' | 'paused'

export type FaultId = 'P0300' | 'P0171' | 'P0217' | 'P0115' | 'P0101' | 'P0120'

export interface FaultDef {
  id: FaultId
  label: string
  dtc: FaultId
  description: string
  behavior: string
}

export interface ScenarioDef {
  id: string
  label: string
  description: string
  faults: FaultId[]
}

export interface SimControls {
  throttle: number   // 0-100
  brake: number      // 0-100
}

export interface SimTelemetry {
  speedKmh: number
  rpm: number
  coolantTempC: number
  engineLoadPct: number
  throttlePct: number
  mafGps: number
  mapKpa: number
  fuelPressureKpa: number
  o2B1s1V: number | null
  o2B1s2V: number | null
}

export interface SimEvent {
  id: string
  at: string
  message: string
  level: 'info' | 'warn' | 'crit'
}

export interface SimSnapshot {
  phase: SimPhase
  controls: SimControls
  telemetry: SimTelemetry
  activeFaults: FaultId[]
  status: EngineStatus
  dtcs: FaultId[]
  distanceM: number
  elapsedS: number
}

export interface ChartPoint {
  t: number
  rpm: number
  temp: number
  speed: number
  load: number
}

export function telemetryToSample(t: SimTelemetry): SensorSample {
  return {
    rpm: Math.round(t.rpm),
    coolant_temp_c: +t.coolantTempC.toFixed(2),
    engine_load_pct: +t.engineLoadPct.toFixed(2),
    speed_kmh: +t.speedKmh.toFixed(2),
    throttle_pct: +t.throttlePct.toFixed(2),
    maf_gps: +t.mafGps.toFixed(3),
    map_kpa: +t.mapKpa.toFixed(2),
    fuel_pressure_kpa: +t.fuelPressureKpa.toFixed(1),
    o2_b1s1_v: t.o2B1s1V == null ? null : +t.o2B1s1V.toFixed(4),
    o2_b1s2_v: t.o2B1s2V == null ? null : +t.o2B1s2V.toFixed(4),
  }
}
