import { motion } from 'framer-motion'
import { AlertOctagon, CheckCircle2, Info, TriangleAlert } from 'lucide-react'
import type { AIResult, ComponentId, ComponentStatus, Diagnostic, SensorKey, SensorSample, Severity } from '@/types/api'
import { COMPONENT_LABEL, SENSOR_META, SENSOR_ORDER, SEVERITY_META, STATUS_META, formatSensor } from '@/lib/domain'
import { Card, DemoBadge, Sparkline } from '@/components/ui'

export function statusesOf(ai: AIResult | undefined | null): Partial<Record<ComponentId, ComponentStatus>> {
  const out: Partial<Record<ComponentId, ComponentStatus>> = {}
  ai?.components.forEach((c) => { out[c.id] = c.status })
  return out
}

const SEV_ICON: Record<Severity, typeof Info> = { none: CheckCircle2, info: Info, warning: TriangleAlert, critical: AlertOctagon }

/** Engine status ring. Shows the REAL overall severity of a stored result — never an invented percentage. */
export function EngineStatus({ severity, mode, flagged, empty }: { severity?: Severity; mode?: string; flagged?: number; empty?: boolean }) {
  const sev = severity ?? 'none'
  const m = empty ? { color: '#6b7482', label: 'No diagnostic yet' } : SEVERITY_META[sev]
  const Icon = empty ? Info : SEV_ICON[sev]
  const r = 52, c = 2 * Math.PI * r
  const fill = empty ? 0 : sev === 'none' ? 1 : sev === 'info' ? 0.75 : sev === 'warning' ? 0.5 : 0.28
  return (
    <div className="flex items-center gap-5">
      <div className="relative h-32 w-32 shrink-0">
        <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90">
          <circle cx="60" cy="60" r={r} stroke="rgba(255,255,255,0.07)" strokeWidth="7" fill="none" />
          <motion.circle cx="60" cy="60" r={r} stroke={m.color} strokeWidth="7" fill="none" strokeLinecap="round" strokeDasharray={c}
            initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - fill) }} transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }}
            style={{ filter: `drop-shadow(0 0 6px ${m.color}88)` }} />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center" style={{ color: m.color }}><Icon size={26} /></div>
      </div>
      <div>
        <p className="eyebrow">Engine status</p>
        <p className="mt-1 text-xl font-semibold" style={{ color: m.color }}>{m.label}</p>
        {!empty && <p className="mt-1 text-xs text-steel-400">{flagged ?? 0} issue(s) flagged{mode === 'DEMO' ? ' by DEMO rules' : mode === 'MODEL' ? ' by the simulation-trained model + rules' : ''}</p>}
        {!empty && mode === 'DEMO' && <div className="mt-2"><DemoBadge title="Rule-based provider. No trained model is integrated.">DEMO ANALYSIS</DemoBadge></div>}
      </div>
    </div>
  )
}

/** One card per sensor: latest value + sparkline of the samples. Missing sensors render as 'not recorded'. */
export function SensorCards({ samples, recorded, stats, keys = SENSOR_ORDER, columns = 'grid-cols-2 xl:grid-cols-5' }: {
  samples: SensorSample[]; recorded: SensorKey[]; stats?: Diagnostic['sensor_summary']; keys?: SensorKey[]; columns?: string
}) {
  return (
    <div className={`grid gap-3 ${columns}`}>
      {keys.map((k) => {
        const meta = SENSOR_META[k]
        const isRecorded = recorded.includes(k)
        const series = samples.map((s) => s[k]).filter((v): v is number => typeof v === 'number')
        const last = series.length ? series[series.length - 1] : stats?.[k]?.mean
        return (
          <div key={k} className={`surface-flat p-3 ${isRecorded ? '' : 'opacity-45'}`}>
            <p className="eyebrow truncate" title={meta.label}>{meta.short}</p>
            {isRecorded ? (
              <>
                <p className="readout mt-1 text-2xl text-white">{formatSensor(k, last)}<span className="ml-1 text-xs font-medium text-steel-400">{meta.unit}</span></p>
                <Sparkline values={series} />
              </>
            ) : <p className="mt-2 text-xs text-steel-400">Not recorded for this engine</p>}
          </div>
        )
      })}
    </div>
  )
}

/** Detail for a selected 3D component, strictly derived from the stored diagnostic. */
export function ComponentInspector({ id, diagnostic }: { id: ComponentId | null; diagnostic: Diagnostic | null }) {
  if (!id) return <p className="text-sm text-steel-400">Select a component on the vehicle (or from the list) to inspect it.</p>
  const comp = diagnostic?.ai_result.components.find((c) => c.id === id)
  const st: ComponentStatus = comp?.status ?? 'not_evaluated'
  const faults = diagnostic?.ai_result.faults.filter((f) => f.component_ids.includes(id)) ?? []
  return (
    <div>
      <div className="flex items-center gap-2">
        <span className="h-2.5 w-2.5 rounded-full" style={{ background: STATUS_META[st].color, boxShadow: `0 0 10px ${STATUS_META[st].color}` }} />
        <h3 className="text-lg font-semibold text-white">{COMPONENT_LABEL[id]}</h3>
        <span className="text-xs" style={{ color: STATUS_META[st].color }}>{STATUS_META[st].label}</span>
      </div>
      {!diagnostic && <p className="mt-2 text-sm text-steel-400">No diagnostic has been run, so this component has not been evaluated.</p>}
      {diagnostic && st === 'not_evaluated' && <p className="mt-2 text-sm text-steel-400">The available parameters do not cover this component.</p>}
      {diagnostic && st === 'ok' && <p className="mt-2 text-sm text-steel-300">No anomaly flagged on the analyzed parameters. This is not proof the part is healthy.</p>}
      {faults.map((f) => (
        <div key={f.id} className="mt-3 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
          <p className="text-sm font-medium text-white">{f.title.en}</p>
          {f.evidence.map((e, i) => <p key={i} className="mt-1 text-xs text-steel-300">{e.note.en}</p>)}
        </div>
      ))}
      {faults.length > 0 && <p className="mt-3 text-[11px] leading-relaxed text-steel-400">Highlighted zones are indicative output of a rule-based DEMO analysis. They are not a physically confirmed fault location.</p>}
    </div>
  )
}

export function FaultCard({ fault }: { fault: AIResult['faults'][number] }) {
  const m = SEVERITY_META[fault.severity]
  return (
    <Card className="!p-0 overflow-hidden" style={{ borderColor: `${m.color}44` }}>
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-4" style={{ background: `linear-gradient(90deg, ${m.color}22, transparent)` }}>
        <div>
          <p className="text-lg font-semibold text-white">{fault.title.en}</p>
          <p className="text-xs text-steel-400">{fault.component_ids.map((c) => COMPONENT_LABEL[c]).join(' · ') || 'No component mapped'}{fault.related_dtc.length ? ` · DTC ${fault.related_dtc.join(', ')}` : ''}</p>
        </div>
        <div className="text-right">
          <span className="rounded-full px-3 py-1 text-xs font-bold" style={{ color: m.color, background: `${m.color}22` }}>{m.label.toUpperCase()}</span>
          <p className="mt-1 text-[11px] text-steel-400">Model confidence: <b>not available</b></p>
        </div>
      </div>
      <div className="grid gap-5 px-5 py-4 md:grid-cols-3">
        <Block title="Supporting evidence">{fault.evidence.map((e, i) => (
          <li key={i}>{e.note.en}{e.threshold && <span className="block text-[11px] text-steel-400">Rule: {e.threshold.en}</span>}</li>))}</Block>
        <Block title="Possible causes">{fault.possible_causes.map((c, i) => <li key={i}>{c.en}</li>)}</Block>
        <Block title="Recommendations">{fault.recommendations.map((c, i) => <li key={i}>{c.en}</li>)}</Block>
      </div>
    </Card>
  )
}
function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (<div><p className="eyebrow mb-2">{title}</p><ul className="list-disc space-y-1.5 pl-4 text-sm text-steel-200 marker:text-volt-400">{children}</ul></div>)
}
