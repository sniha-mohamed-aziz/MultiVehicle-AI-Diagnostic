import { describe, expect, it } from 'vitest'
import { DATA_SOURCE_META, formatSensor, sourceOfDeviceKind, timeAgo, vehicleLabel, worstStatus } from './domain'

describe('domain helpers', () => {
  it('formats sensor values with per-sensor precision and a dash for missing data', () => {
    expect(formatSensor('rpm', 2849.6)).toBe('2850')
    expect(formatSensor('coolant_temp_c', 92.04)).toBe('92.0')
    expect(formatSensor('o2_b1s1_v', 0.4567)).toBe('0.46')
    expect(formatSensor('o2_b1s1_v', null)).toBe('—')
    expect(formatSensor('rpm', undefined)).toBe('—')
  })

  it('picks the worst component status, never inventing health', () => {
    expect(worstStatus(['ok', 'warning', 'not_evaluated'])).toBe('warning')
    expect(worstStatus(['ok', 'critical', 'warning'])).toBe('critical')
    expect(worstStatus(['ok', 'ok'])).toBe('ok')
    expect(worstStatus(['not_evaluated', 'not_evaluated'])).toBe('not_evaluated')
    expect(worstStatus([])).toBe('not_evaluated')
  })

  it('formats relative time', () => {
    const now = new Date('2026-11-10T12:00:00Z').getTime()
    expect(timeAgo('2026-11-10T11:59:40Z', now)).toBe('just now')
    expect(timeAgo('2026-11-10T11:30:00Z', now)).toBe('30 min ago')
    expect(timeAgo('2026-11-10T09:00:00Z', now)).toBe('3 h ago')
    expect(timeAgo('2026-11-05T12:00:00Z', now)).toBe('5 d ago')
  })

  it('builds vehicle labels', () => {
    expect(vehicleLabel({ brand: 'BMW', model: '3 Series', year: 2021 })).toBe('BMW 3 Series · 2021')
    expect(vehicleLabel({ brand: 'BMW', model: '3 Series' })).toBe('BMW 3 Series')
  })
})

describe('device data sources', () => {
  it('device streams are always labelled with their simulated source, never as real', () => {
    expect(sourceOfDeviceKind('obd_emulator')).toBe('obd_emulator')
    expect(sourceOfDeviceKind('wokwi')).toBe('wokwi')
    expect(sourceOfDeviceKind(undefined)).toBe('wokwi')
  })
  it('has an honest label for every backend data source', () => {
    for (const k of ['simulated', 'dataset', 'wokwi', 'obd_emulator', 'real'] as const) expect(DATA_SOURCE_META[k].label.length).toBeGreaterThan(0)
    expect(DATA_SOURCE_META.wokwi.hint).toMatch(/not measured on a vehicle/)
    expect(DATA_SOURCE_META.obd_emulator.hint).toMatch(/not measured on a vehicle/)
  })
})
