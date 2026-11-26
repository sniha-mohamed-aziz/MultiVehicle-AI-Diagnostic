import type { ComponentId, SensorKey } from '@/types/api'

/** World convention: vehicle length along X, front of the car toward +X, Y up. */
export type V3 = [number, number, number]

export const CAR_LENGTH = 4.7
export const GENERIC_BOUNDS = { minX: -2.4, maxX: 2.4 }

export type PresetName = 'iso' | 'front' | 'rear' | 'side' | 'top' | 'engine' | 'scan'
export interface CamGoal { pos: V3; target: V3 }

export const PRESETS: Record<PresetName, CamGoal> = {
  iso: { pos: [5.6, 2.1, 5.2], target: [0, 0.7, 0] },
  front: { pos: [8.2, 1.35, 0.01], target: [0, 0.7, 0] },
  rear: { pos: [-8.2, 1.35, 0.01], target: [0, 0.7, 0] },
  side: { pos: [0.01, 1.25, 8.4], target: [0, 0.7, 0] },
  top: { pos: [0.2, 10.2, 0.2], target: [0, 0.4, 0] },
  engine: { pos: [4.4, 2.3, 2.7], target: [1.45, 0.65, 0] },
  scan: { pos: [3.2, 1.7, 7.0], target: [0, 0.7, 0] },
}

export const PRESET_LABEL: Record<Exclude<PresetName, 'scan'>, string> = {
  iso: '3/4', front: 'Front', rear: 'Rear', side: 'Side', top: 'Top', engine: 'Engine bay',
}

/** Where each inspectable component sits on the GENERIC reference body. */
export const GENERIC_ANCHORS: Record<ComponentId, V3> = {
  engine: [1.45, 0.66, 0],
  cooling: [2.08, 0.62, 0],
  intake: [1.28, 0.93, 0.42],
  fuel: [1.62, 0.95, -0.34],
  exhaust: [0.45, 0.36, 0.28],
  ecu: [1.1, 0.8, -0.55],
}

/** Where each SENSOR is read on the generic body (illustrative placement, not a wiring diagram). */
export const SENSOR_ANCHORS: Record<SensorKey, V3> = {
  rpm: [1.15, 0.5, 0],
  coolant_temp_c: [1.82, 0.74, 0.22],
  engine_load_pct: [1.45, 0.84, -0.08],
  speed_kmh: [1.38, 0.36, 0.84],
  throttle_pct: [1.05, 0.93, 0.3],
  maf_gps: [1.55, 0.99, 0.5],
  map_kpa: [1.2, 0.9, 0.12],
  fuel_pressure_kpa: [1.62, 0.9, -0.2],
  o2_b1s1_v: [1.0, 0.5, 0.28],
  o2_b1s2_v: [-0.2, 0.36, 0.28],
}

/** Which component a sensor belongs to (used to colour its point once results exist). */
export const SENSOR_COMPONENT: Record<SensorKey, ComponentId> = {
  rpm: 'engine', coolant_temp_c: 'cooling', engine_load_pct: 'ecu', speed_kmh: 'ecu', throttle_pct: 'intake',
  maf_gps: 'intake', map_kpa: 'intake', fuel_pressure_kpa: 'fuel', o2_b1s1_v: 'exhaust', o2_b1s2_v: 'exhaust',
}

export const BG = '#07080b'
