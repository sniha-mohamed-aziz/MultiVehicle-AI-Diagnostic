import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '@/services/api'
import type { Diagnostic, SensorSample, Vehicle } from '@/types/api'

/**
 * Diagnostic state machine. Every phase maps to a REAL step, so the scan animation can never
 * run ahead of the data:
 *   acquiring : readings are being fetched from the backend one by one (progress = samples / target)
 *   analyzing : POST /diagnostics/ is in flight (indeterminate — no fake percentage)
 *   complete  : the stored result came back; fault highlighting may be shown
 */
export type Phase = 'idle' | 'acquiring' | 'analyzing' | 'complete' | 'error'

export interface RunState {
  phase: Phase
  samples: SensorSample[]
  target: number
  result: Diagnostic | null
  error: string | null
}

const INITIAL: RunState = { phase: 'idle', samples: [], target: 12, result: null, error: null }

export interface StartParams {
  vehicle: Vehicle
  scenario: string
  dtcCodes: string[]
  sampleCount?: number
  intervalMs?: number
}

const sleep = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms)
    signal.addEventListener('abort', () => { clearTimeout(t); reject(new DOMException('aborted', 'AbortError')) }, { once: true })
  })

export function useDiagnosticRun() {
  const [state, setState] = useState<RunState>(INITIAL)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => () => abortRef.current?.abort(), [])

  const reset = useCallback(() => {
    abortRef.current?.abort()
    setState(INITIAL)
  }, [])

  const start = useCallback(async ({ vehicle, scenario, dtcCodes, sampleCount = 12, intervalMs = 450 }: StartParams) => {
    abortRef.current?.abort()
    const ac = new AbortController()
    abortRef.current = ac
    setState({ phase: 'acquiring', samples: [], target: sampleCount, result: null, error: null })
    try {
      const collected: SensorSample[] = []
      for (let seq = 0; seq < sampleCount; seq++) {
        const t0 = performance.now()
        const r = await api.reading(scenario, seq, vehicle.spec.fuel_type, ac.signal)
        if (ac.signal.aborted) return
        collected.push(r.readings)
        setState((s) => ({ ...s, samples: [...collected] }))
        const spent = performance.now() - t0
        if (seq < sampleCount - 1) await sleep(Math.max(0, intervalMs - spent), ac.signal)
      }
      setState((s) => ({ ...s, phase: 'analyzing' }))
      const result = await api.createDiagnostic({ vehicle_id: vehicle.id, data_source: 'simulated', scenario, samples: collected, dtc_codes: dtcCodes })
      if (ac.signal.aborted) return
      setState((s) => ({ ...s, phase: 'complete', result }))
    } catch (e) {
      if ((e as Error).name === 'AbortError' || ac.signal.aborted) return
      const msg = e instanceof ApiError ? e.message : 'Unexpected error during diagnostic.'
      setState((s) => ({ ...s, phase: 'error', error: msg }))
    }
  }, [])

  /** Diagnose the most recent window of a live device stream (Wokwi virtual ECU / software OBD emulator via the gateway). */
  const startFromDevice = useCallback(async ({ vehicle, deviceId, window = 60 }: { vehicle: Vehicle; deviceId: string; window?: number }) => {
    abortRef.current?.abort()
    const ac = new AbortController()
    abortRef.current = ac
    setState({ phase: 'acquiring', samples: [], target: window, result: null, error: null })
    try {
      const got = await api.deviceSamples(deviceId, window, ac.signal)
      if (ac.signal.aborted) return
      setState((s) => ({ ...s, samples: got.samples, target: Math.max(1, got.samples.length) }))
      setState((s) => ({ ...s, phase: 'analyzing' }))
      const result = await api.diagnosticFromDevice({ vehicle_id: vehicle.id, device_id: deviceId, window })
      if (ac.signal.aborted) return
      setState((s) => ({ ...s, phase: 'complete', result }))
    } catch (e) {
      if ((e as Error).name === 'AbortError' || ac.signal.aborted) return
      const msg = e instanceof ApiError ? e.message : 'Unexpected error during diagnostic.'
      setState((s) => ({ ...s, phase: 'error', error: msg }))
    }
  }, [])

  return { ...state, start, startFromDevice, reset, progress: state.phase === 'idle' ? 0 : Math.min(1, state.samples.length / state.target) }
}
