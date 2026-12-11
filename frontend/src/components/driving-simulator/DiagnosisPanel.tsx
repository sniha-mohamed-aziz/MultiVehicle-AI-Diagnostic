import { Link } from 'react-router-dom'
import { BrainCircuit, Loader2, PlayCircle } from 'lucide-react'
import { Card, Button, SeverityBadge, SourceBadge, ModelBadge, DemoBadge } from '@/components/ui'
import type { Diagnostic, Vehicle } from '@/types/api'
import type { SimSnapshot } from './simulator.types'

export function DiagnosisPanel({ snap, vehicle, vehicles, onVehicleChange, onRun, loading, error, result }:
  { snap: SimSnapshot; vehicle: Vehicle | null; vehicles: Vehicle[]; onVehicleChange: (id: number) => void; onRun: () => void; loading: boolean; error: string | null; result: Diagnostic | null }) {
  return (
    <Card className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="eyebrow flex items-center gap-2"><BrainCircuit size={14} className="text-cyan-300" />AI Diagnosis (existing AutoDiag Pro system)</p>
        {result?.ai_result.mode === 'MODEL' ? <ModelBadge /> : <DemoBadge>DEMO ANALYSIS</DemoBadge>}
      </div>

      <div className="grid gap-3 md:grid-cols-[1fr_auto] md:items-end">
        <label className="block">
          <span className="eyebrow mb-1.5 block">Vehicle for diagnosis</span>
          <select className="field" value={vehicle?.id ?? ''} onChange={(e) => onVehicleChange(Number(e.target.value))}>
            <option value="" disabled>Select a registered vehicle</option>
            {vehicles.map((v) => <option key={v.id} value={v.id}>{v.spec.brand} {v.spec.model} ({v.manufacturing_year}) - {v.matricule}</option>)}
          </select>
          <span className="mt-1 block text-[11px] text-steel-400">Uses the existing backend diagnostic endpoint (`/api/diagnostics/`) and AI provider.</span>
        </label>
        <Button onClick={onRun} disabled={loading || !vehicle} className="!h-11">
          {loading ? <><Loader2 size={16} className="animate-spin" />Analyzing...</> : <><PlayCircle size={16} />RUN AI DIAGNOSIS</>}
        </Button>
      </div>

      <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-[11px] text-steel-300">
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          <span>Samples buffer: <b className="text-white">{snap.phase === 'stopped' ? 'current snapshot' : 'live rolling window'}</b></span>
          <span>Active DTCs: <b className="text-white">{snap.dtcs.length ? snap.dtcs.join(', ') : 'none'}</b></span>
          <span>Data source sent: <b className="text-white">simulated</b></span>
        </div>
      </div>

      {error && <p role="alert" className="text-sm text-crit">{error}</p>}

      {result && (
        <div className="space-y-3 rounded-xl border border-cyan-400/20 bg-cyan-500/[0.05] p-4">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={result.severity} />
            <SourceBadge source={result.data_source} />
            <span className="text-[11px] text-steel-400">Diagnostic #{result.id}</span>
            <span className="text-[11px] text-steel-400">Faults: {result.fault_count}</span>
          </div>
          <p className="text-sm text-steel-100">{result.ai_result.summary.en}</p>
          {result.dtc_codes.length > 0 && (
            <div>
              <p className="eyebrow mb-1">DTC codes</p>
              <div className="flex flex-wrap gap-1.5">
                {result.dtc_codes.map((d) => (
                  <span key={d.code} className="rounded-full border border-orange-400/30 bg-orange-500/10 px-2.5 py-1 text-[11px] text-orange-100" title={d.description?.en ?? d.code}>
                    {d.code}{d.description?.en ? ` - ${d.description.en}` : ''}
                  </span>
                ))}
              </div>
            </div>
          )}
          {result.ai_result.faults.length > 0 && (
            <div>
              <p className="eyebrow mb-1">Detected findings</p>
              <ul className="space-y-1.5">
                {result.ai_result.faults.slice(0, 6).map((f) => (
                  <li key={f.id} className="rounded-lg border border-white/[0.06] bg-black/10 px-3 py-2 text-[12px] text-steel-200">
                    <span className="font-semibold text-white">{f.title.en}</span>
                    <span className="text-steel-400"> ({f.severity})</span>
                    {f.recommendations[0] && <div className="mt-0.5 text-[11px] text-steel-400">Recommendation: {f.recommendations[0].en}</div>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Link to={`/results/${result.id}`} className="inline-block"><Button variant="ghost" className="!h-9">Open full result</Button></Link>
        </div>
      )}
    </Card>
  )
}
