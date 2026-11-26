import { useCallback, useEffect, useRef, useState } from 'react'
import { useReducedMotion as useFramerReducedMotion } from 'framer-motion'
import { useApp, type QualityPref } from '@/store/app'

/* ── async data ── */
export interface AsyncState<T> { data?: T; error?: Error; loading: boolean }

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]): AsyncState<T> & { reload: () => void } {
  const [state, setState] = useState<AsyncState<T>>({ loading: true })
  const [tick, setTick] = useState(0)
  const fnRef = useRef(fn)
  fnRef.current = fn
  useEffect(() => {
    let alive = true
    setState((s) => ({ data: s.data, loading: true }))
    fnRef.current().then(
      (data) => alive && setState({ data, loading: false }),
      (error: Error) => alive && setState({ error, loading: false }),
    )
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { ...state, reload }
}

/* ── motion preference: in-app override > OS setting ── */
export function useReducedMotion(): boolean {
  const system = useFramerReducedMotion()
  const pref = useApp((s) => s.motion)
  return pref === 'reduce' ? true : pref === 'full' ? false : !!system
}

/* ── WebGL capability (?nowebgl=1 forces the fallback, useful for testing) ── */
let webglCache: boolean | null = null
export function detectWebGL(): boolean {
  if (typeof window === 'undefined') return false
  if (new URLSearchParams(window.location.search).has('nowebgl')) return false
  if (webglCache !== null) return webglCache
  try {
    const c = document.createElement('canvas')
    webglCache = !!(c.getContext('webgl2') || c.getContext('webgl'))
  } catch {
    webglCache = false
  }
  return webglCache
}

/* ── quality tier ── */
export type Tier = 'low' | 'medium' | 'high'
export function baseTier(pref: QualityPref): Tier {
  if (pref !== 'auto') return pref
  if (typeof window === 'undefined') return 'medium'
  const coarse = window.matchMedia?.('(pointer: coarse)').matches
  const mem = (navigator as Navigator & { deviceMemory?: number }).deviceMemory
  const cores = navigator.hardwareConcurrency ?? 4
  if (coarse || (mem !== undefined && mem <= 4) || cores <= 4) return 'medium'
  return 'high'
}

export function useDocumentMotionFlag() {
  const reduced = useReducedMotion()
  useEffect(() => {
    document.documentElement.dataset.motion = reduced ? 'reduce' : 'full'
  }, [reduced])
}

export function useMediaQuery(q: string): boolean {
  const [m, setM] = useState(() => (typeof window !== 'undefined' ? window.matchMedia(q).matches : false))
  useEffect(() => {
    const mq = window.matchMedia(q)
    const on = () => setM(mq.matches)
    mq.addEventListener('change', on)
    on()
    return () => mq.removeEventListener('change', on)
  }, [q])
  return m
}
