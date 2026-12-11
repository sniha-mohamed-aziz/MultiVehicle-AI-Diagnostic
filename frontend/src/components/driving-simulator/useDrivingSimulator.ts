import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '@/services/api'
import type { Diagnostic, Vehicle } from '@/types/api'
import { applyScenario, clearFaults, computeTelemetry, createEngine, pauseEngine, pushEvent, resetEngine, setBrake, setThrottle, snapshot, startEngine, step, stopEngine, toggleFault, type EngineState } from './simulator.engine'
import { telemetryToSample, type ChartPoint, type FaultId, type SimEvent, type SimSnapshot } from './simulator.types'
import { SCENARIOS } from './simulator.scenarios'

export function useDrivingSimulator() {
  const engineRef = useRef<EngineState>(createEngine())
  const [snap, setSnap] = useState<SimSnapshot>(() => snapshot(engineRef.current))
  const [events, setEvents] = useState<SimEvent[]>(engineRef.current.events)
  const [history, setHistory] = useState<ChartPoint[]>([])
  const [diagLoading, setDiagLoading] = useState(false)
  const [diagError, setDiagError] = useState<string | null>(null)
  const [diagResult, setDiagResult] = useState<Diagnostic | null>(null)
  const samplesRef = useRef<ReturnType<typeof telemetryToSample>[]>([])
  const rafRef = useRef<number | null>(null)
  const lastRef = useRef<number | null>(null)

  const sync = useCallback(() => {
    const s = engineRef.current
    setSnap(snapshot(s))
    setEvents([...s.events])
    setHistory([...s.history])
  }, [])

  useEffect(() => {
    const loop = (ts: number) => {
      const last = lastRef.current ?? ts
      const dt = Math.min(0.05, (ts - last) / 1000)
      lastRef.current = ts
      const s = engineRef.current
      step(s, dt)
      // keep a rolling buffer of samples for diagnosis (1 per ~0.5s)
      if (s.phase === 'running') {
        const buf = samplesRef.current
        const lastT = (s as any)._lastSampleT ?? -1
        if (s.elapsedS - lastT >= 0.5) {
          buf.push(telemetryToSample(computeTelemetry(s)))
          if (buf.length > 120) buf.splice(0, buf.length - 120)
          ;(s as any)._lastSampleT = s.elapsedS
        }
      }
      sync()
      rafRef.current = requestAnimationFrame(loop)
    }
    rafRef.current = requestAnimationFrame(loop)
    return () => { if (rafRef.current) cancelAnimationFrame(rafRef.current) }
  }, [sync])

  const act = useCallback((fn: (s: EngineState) => void) => { fn(engineRef.current); sync() }, [sync])

  const start = useCallback(() => act(startEngine), [act])
  const stop = useCallback(() => act(stopEngine), [act])
  const pause = useCallback(() => act(pauseEngine), [act])
  const reset = useCallback(() => { samplesRef.current = []; setDiagResult(null); setDiagError(null); act((s) => { resetEngine(s); (s as any)._lastSampleT = -1 }) }, [act])
  const throttle = useCallback((v: number) => act((s) => setThrottle(s, v)), [act])
  const brake = useCallback((v: number) => act((s) => setBrake(s, v)), [act])
  const toggleFaultFn = useCallback((id: FaultId) => act((s) => toggleFault(s, id)), [act])
  const clearAllFaults = useCallback(() => act(clearFaults), [act])
  const applyScenarioFn = useCallback((id: string) => {
    const sc = SCENARIOS.find((x) => x.id === id)
    if (!sc) return
    act((s) => applyScenario(s, sc.faults, sc.label))
  }, [act])

  const runDiagnosis = useCallback(async (vehicle: Vehicle | null) => {
    if (!vehicle) { setDiagError('Select a registered vehicle first (same as the Diagnostic page).'); return }
    setDiagLoading(true); setDiagError(null)
    const s = engineRef.current
    pushEvent(s, 'AI diagnosis started.', 'info'); sync()
    try {
      // collect a window of samples (at least 10). If not enough, synthesize by sampling current telemetry.
      let samples = samplesRef.current.slice(-60)
      if (samples.length < 10) {
        const cur = telemetryToSample(computeTelemetry(s))
        samples = Array.from({ length: 12 }, () => ({ ...cur }))
      }
      const dtcs = Array.from(s.activeFaults)
      const result = await api.createDiagnostic({ vehicle_id: vehicle.id, data_source: 'simulated', scenario: null, samples, dtc_codes: dtcs })
      pushEvent(engineRef.current, `Diagnosis completed: ${result.severity} (${result.fault_count} fault(s)).`, result.fault_count ? 'warn' : 'info')
      setDiagResult(result)
      sync()
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'Diagnosis failed.'
      pushEvent(engineRef.current, `Diagnosis failed: ${msg}`, 'crit')
      setDiagError(msg)
      sync()
    } finally {
      setDiagLoading(false)
    }
  }, [sync])

  return { snap, events, history, start, stop, pause, reset, throttle, brake, toggleFault: toggleFaultFn, clearAllFaults, applyScenario: applyScenarioFn, runDiagnosis, diagLoading, diagError, diagResult }
}
