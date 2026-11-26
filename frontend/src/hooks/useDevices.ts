import { useEffect, useState } from 'react'
import { api } from '@/services/api'
import type { DeviceStatus } from '@/types/api'

/** Polls the backend's device registry (Wokwi gateway / OBD gateway) while `enabled`. */
export function useDevices(enabled: boolean, intervalMs = 2000) {
  const [devices, setDevices] = useState<DeviceStatus[]>([])
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (!enabled) return
    const ac = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    const tick = async () => {
      try { setDevices(await api.devices(ac.signal)); setError(null) }
      catch (e) { if ((e as Error).name !== 'AbortError') setError((e as Error).message) }
      if (!ac.signal.aborted) timer = setTimeout(tick, intervalMs)
    }
    void tick()
    return () => { ac.abort(); clearTimeout(timer) }
  }, [enabled, intervalMs])
  return { devices, error }
}
