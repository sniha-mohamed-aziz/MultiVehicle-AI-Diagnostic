import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Box, Layers, Pause, Play, RotateCcw } from 'lucide-react'
import type { ComponentId, ComponentStatus, SensorKey, VisualAsset } from '@/types/api'
import type { Phase } from '@/hooks/useDiagnosticRun'
import { baseTier, detectWebGL, useReducedMotion, type Tier } from '@/hooks/common'
import { useApp } from '@/store/app'
import { COMPONENT_LABEL, COMPONENT_ORDER, STATUS_META } from '@/lib/domain'
import { PRESET_LABEL, type PresetName } from './constants'
import { VehicleFallback } from './VehicleFallback'

// Three.js / R3F / drei live in this lazy chunk and are only fetched when the viewer scrolls into view.
const Stage = lazy(() => import('./Stage'))

export interface VehicleViewerProps {
  visual: VisualAsset | null
  vehicleName: string | null
  statuses: Partial<Record<ComponentId, ComponentStatus>>
  reveal: boolean
  recorded?: SensorKey[]
  phase?: Phase
  progress?: number
  acquired?: number
  selected: ComponentId | null
  onSelect: (id: ComponentId | null) => void
  className?: string
  /** 'compact' hides the preset bar (used in small cards). */
  compact?: boolean
  presetRequest?: { name: PresetName; nonce: number }
}

const GENERIC: VisualAsset = { mode: 'generic', url: null, component_map: {}, license: null, note: 'Generic reference body.' }

function useInView<T extends Element>() {
  const ref = useRef<T>(null)
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el || seen) return
    if (!('IntersectionObserver' in window)) { setSeen(true); return }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect() } }, { rootMargin: '200px' })
    io.observe(el)
    return () => io.disconnect()
  }, [seen])
  return [ref, seen] as const
}

export function VehicleViewer(props: VehicleViewerProps) {
  const { statuses, reveal, selected, onSelect, phase = 'idle', progress = 0, acquired = 0, compact } = props
  const visual = props.visual ?? GENERIC
  const reduced = useReducedMotion()
  const qualityPref = useApp((s) => s.quality)
  const [hostRef, seen] = useInView<HTMLDivElement>()
  const [webgl] = useState(detectWebGL)
  const [failed, setFailed] = useState(false)
  const [tierStep, setTierStep] = useState(0)
  const [preset, setPreset] = useState<PresetName>('iso')
  const [nonce, setNonce] = useState(0)
  const [auto, setAuto] = useState(true)
  const [xray, setXray] = useState(false)

  const tier: Tier = (['high', 'medium', 'low'] as Tier[])[Math.min(2, ['high', 'medium', 'low'].indexOf(baseTier(qualityPref)) + (qualityPref === 'auto' ? tierStep : 0))]
  const scanning = phase === 'acquiring' || phase === 'analyzing'

  // external camera requests (e.g. start of a scan)
  const reqNonce = props.presetRequest?.nonce
  useEffect(() => {
    if (props.presetRequest) { setPreset(props.presetRequest.name); setNonce((n) => n + 1) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reqNonce])

  const go = (p: PresetName) => { onSelect(null); setPreset(p); setNonce((n) => n + 1) }
  const use3d = webgl && !failed
  const bodyOpacity = xray || selected || scanning ? 0.2 : 1

  const label = visual.mode === 'exact' ? `${props.vehicleName ?? 'Vehicle'} · licensed 3D model` : 'Generic reference body'

  return (
    <div ref={hostRef} className={`relative overflow-hidden rounded-[22px] border border-white/[0.07] bg-ink-950 ${props.className ?? ''}`}
      aria-label={`Interactive 3D vehicle viewer. ${label}.`}>
      <div className="absolute inset-0">
        {use3d ? (
          seen && (
            <Suspense fallback={<LoadingVeil />}>
              <Stage visual={visual} statuses={statuses} reveal={reveal} recorded={props.recorded ?? []} phase={phase} progress={progress} acquired={acquired}
                selected={selected} onSelect={onSelect} preset={preset} presetNonce={nonce} tier={tier} reduced={reduced} autoRotate={auto} xray={bodyOpacity}
                onDecline={() => setTierStep((s) => Math.min(2, s + 1))} onFail={() => setFailed(true)} />
            </Suspense>
          )
        ) : (
          <div className="flex h-full items-center justify-center p-6">
            <VehicleFallback statuses={statuses} reveal={reveal} selected={selected} onSelect={onSelect} genericNote={visual.mode === 'generic'} />
          </div>
        )}
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_50%_100%,transparent_40%,rgba(6,7,10,0.65)_100%)]" />
      </div>

      {/* Provenance badges: never imply this is the selected car unless a licensed model is loaded */}
      <div className="pointer-events-none absolute left-4 top-4 flex flex-wrap gap-2">
        <span className={`glass rounded-full px-3 py-1 text-[11px] font-medium ${visual.mode === 'exact' ? 'text-ok' : 'text-warn'}`} title={visual.note}>
          {label}
        </span>
        {!use3d && <span className="glass rounded-full px-3 py-1 text-[11px] text-steel-300">{webgl ? '3D unavailable — 2D schematic' : 'WebGL unavailable — 2D schematic'}</span>}
        {use3d && <span className="glass rounded-full px-3 py-1 text-[11px] text-steel-300">Quality · {tier}</span>}
      </div>

      {!compact && (
        <div className="absolute left-3 right-3 top-[3.4rem] flex flex-col gap-2">
          <div className="glass flex max-w-full self-start overflow-x-auto rounded-full p-1" role="group" aria-label="Camera presets">
            {(Object.keys(PRESET_LABEL) as (keyof typeof PRESET_LABEL)[]).map((k) => (
              <button key={k} onClick={() => go(k)} disabled={!use3d}
                className={`shrink-0 rounded-full px-3 py-1 text-[11px] font-medium transition disabled:opacity-40 ${preset === k && !selected ? 'bg-volt-500 text-white' : 'text-steel-200 hover:bg-white/10'}`}>
                {PRESET_LABEL[k]}
              </button>
            ))}
          </div>
          <div className="flex gap-2">
            <IconBtn label={auto ? 'Pause rotation' : 'Start rotation'} onClick={() => setAuto((a) => !a)} disabled={!use3d}>{auto ? <Pause size={14} /> : <Play size={14} />}</IconBtn>
            <IconBtn label="Toggle X-ray body" active={xray} onClick={() => setXray((x) => !x)} disabled={!use3d}><Layers size={14} /></IconBtn>
            <IconBtn label="Reset view" onClick={() => go('iso')} disabled={!use3d}><RotateCcw size={14} /></IconBtn>
          </div>
        </div>
      )}

      {/* Keyboard- and touch-accessible component list (the 3D picking path is pointer-only) */}
      <div className="absolute inset-x-3 bottom-3 flex flex-col items-center gap-2">
        {use3d && !compact && <p className="pointer-events-none hidden text-[10px] text-steel-400 md:block"><Box className="mr-1 inline" size={10} />Drag to rotate · scroll to zoom · click a component</p>}
        <div className="flex flex-wrap items-center justify-center gap-1.5">
        {COMPONENT_ORDER.map((id) => {
          const st = statuses[id]
          const color = !reveal || !st ? STATUS_META.not_evaluated.color : STATUS_META[st].color
          const mapped = visual.mode === 'generic' || id in visual.component_map
          return (
            <button key={id} onClick={() => onSelect(selected === id ? null : id)} disabled={!mapped} aria-pressed={selected === id}
              className={`glass flex items-center gap-2 rounded-full px-3 py-1.5 text-[11px] transition disabled:opacity-30 ${selected === id ? 'ring-1 ring-volt-400 text-white' : 'text-steel-200 hover:text-white'}`}>
              <span className="h-2 w-2 rounded-full" style={{ background: color, boxShadow: reveal && st && st !== 'ok' && st !== 'not_evaluated' ? `0 0 8px ${color}` : undefined }} />
              {COMPONENT_LABEL[id]}
            </button>
          )
        })}
        </div>
      </div>
    </div>
  )
}

function IconBtn({ children, label, onClick, active, disabled }: { children: React.ReactNode; label: string; onClick: () => void; active?: boolean; disabled?: boolean }) {
  return (
    <button aria-label={label} title={label} onClick={onClick} disabled={disabled}
      className={`glass flex h-8 w-8 items-center justify-center rounded-full transition disabled:opacity-40 ${active ? 'text-volt-300 ring-1 ring-volt-400' : 'text-steel-200 hover:text-white'}`}>
      {children}
    </button>
  )
}

function LoadingVeil() {
  return (
    <div className="flex h-full w-full items-center justify-center">
      <div className="flex items-center gap-3 text-steel-400"><span className="h-3 w-3 animate-pulse rounded-full bg-volt-500" /><span className="eyebrow">Loading 3D scene</span></div>
    </div>
  )
}
