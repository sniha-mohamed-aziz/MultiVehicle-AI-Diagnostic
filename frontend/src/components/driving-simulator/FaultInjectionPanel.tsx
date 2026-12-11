import { AlertTriangle, Wrench, ZapOff } from 'lucide-react'
import { Card, Button } from '@/components/ui'
import { FAULTS, SCENARIOS } from './simulator.scenarios'
import type { FaultId, SimSnapshot } from './simulator.types'

export function FaultInjectionPanel({ snap, onToggleFault, onApplyScenario, onClear }:
  { snap: SimSnapshot; onToggleFault: (id: FaultId) => void; onApplyScenario: (id: string) => void; onClear: () => void }) {
  return (
    <Card className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="eyebrow">Fault injection</p>
        <Button variant="ghost" className="!h-8 !px-3 text-[11px]" onClick={onClear}><ZapOff size={13} />Clear all</Button>
      </div>

      <div className="space-y-2">
        {FAULTS.map((f) => {
          const active = snap.activeFaults.includes(f.id)
          return (
            <button key={f.id} onClick={() => onToggleFault(f.id)}
              className={`w-full rounded-xl border px-3 py-2.5 text-left transition ${active ? 'border-orange-400/60 bg-orange-500/10' : 'border-white/10 bg-white/[0.02] hover:bg-white/[0.05]'}`}>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertTriangle size={14} className={active ? 'text-orange-300' : 'text-steel-400'} />
                  <span className="text-sm font-semibold text-white">{f.label}</span>
                </div>
                <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${active ? 'bg-orange-400/20 text-orange-200' : 'bg-white/5 text-steel-400'}`}>{f.dtc}</span>
              </div>
              <p className="mt-1 text-[11px] text-steel-400">{f.description}</p>
              <p className="mt-0.5 text-[10px] text-steel-500">{active ? 'ACTIVE - click to disable' : 'Click to inject'}</p>
            </button>
          )
        })}
      </div>

      <div className="hairline" />
      <p className="eyebrow flex items-center gap-2"><Wrench size={12} />Scenarios</p>
      <div className="grid grid-cols-1 gap-2">
        {SCENARIOS.map((sc) => (
          <button key={sc.id} onClick={() => onApplyScenario(sc.id)}
            className="rounded-xl border border-white/10 bg-white/[0.02] px-3 py-2 text-left hover:border-cyan-400/40 hover:bg-cyan-500/[0.06]">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-white">{sc.label}</span>
              <span className="text-[10px] text-steel-400">{sc.faults.length ? sc.faults.join(', ') : 'No DTC'}</span>
            </div>
            <p className="mt-0.5 text-[10px] text-steel-400">{sc.description}</p>
          </button>
        ))}
      </div>
    </Card>
  )
}
