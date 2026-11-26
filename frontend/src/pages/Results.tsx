import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Download, FileText, Printer } from 'lucide-react'
import { api, ApiError } from '@/services/api'
import { useAsync } from '@/hooks/common'
import { downloadPdf, printPdf } from '@/lib/pdf'
import { VehicleViewer } from '@/components/vehicle3d/VehicleViewer'
import { FaultCard, SensorCards, statusesOf } from '@/components/diag'
import { Button, Card, DemoBadge, ErrorState, PageHeader, SeverityBadge, Skeleton, SourceBadge, ModelBadge } from '@/components/ui'
import { SEVERITY_META, formatDate, vehicleLabel } from '@/lib/domain'
import type { ComponentId } from '@/types/api'

export default function Results() {
  const { id } = useParams()
  const { data: d, error, loading, reload } = useAsync(() => api.diagnostic(Number(id)), [id])
  const [selected, setSelected] = useState<ComponentId | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')

  if (error) return <ErrorState error={error} onRetry={reload} />
  if (loading || !d) return <Skeleton className="h-[600px]" />

  const ai = d.ai_result
  const m = SEVERITY_META[d.severity]
  const v = d.vehicle

  const withReport = async (fn: (reportId: number, ref: string) => Promise<void>) => {
    setBusy(true); setMsg('')
    try {
      const r = d.report ?? (await api.generateReport(d.id))
      await fn(r.id, r.reference)
      if (!d.report) reload()
    } catch (e) { setMsg(e instanceof ApiError ? e.message : 'Report action failed.') } finally { setBusy(false) }
  }

  return (
    <div className="space-y-6">
      <PageHeader eyebrow={`Diagnostic #${d.id}`} title="Diagnostic results" subtitle={`${vehicleLabel({ brand: v.spec.brand, model: v.spec.model, year: v.manufacturing_year })} · ${v.matricule} · ${formatDate(d.created_at)}`}
        actions={<><SourceBadge source={d.data_source} />{ai.mode === 'MODEL' && <ModelBadge />}{ai.mode === 'DEMO' && <DemoBadge title="Rule-based provider, no trained model">DEMO ANALYSIS</DemoBadge>}{d.is_demo && <DemoBadge>DEMO RECORD</DemoBadge>}</>} />

      <div className="rounded-2xl border p-5" style={{ borderColor: `${m.color}55`, background: `linear-gradient(100deg, ${m.color}1f, transparent 70%)` }}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="eyebrow">Overall severity</p>
            <p className="mt-1 text-2xl font-semibold" style={{ color: m.color }}>{m.label}</p>
            <p className="mt-2 max-w-3xl text-sm text-steel-200">{ai.summary.en}</p>
          </div>
          <div className="text-right text-sm">
            <p className="eyebrow">Model confidence</p>
            <p className="mt-1 font-semibold text-white">{ai.confidence === null ? 'Not available' : `${Math.round(ai.confidence * 100)}%`}</p>
            <p className="text-[11px] text-steel-400">{ai.is_trained_model ? 'Simulation-trained model: scores are not calibrated probabilities' : 'No trained model — no confidence is claimed'}</p>
          </div>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <VehicleViewer visual={v.spec.visual} vehicleName={vehicleLabel({ brand: v.spec.brand, model: v.spec.model })} statuses={statusesOf(ai)} reveal
          recorded={v.spec.supported_parameters.recorded} selected={selected} onSelect={setSelected} className="h-[420px] md:h-[520px]" />
        <div className="space-y-5">
          <Card>
            <p className="eyebrow mb-3">Components (DEMO rules)</p>
            <ul className="space-y-2">{ai.components.map((c) => (
              <li key={c.id}><button onClick={() => setSelected(selected === c.id ? null : c.id)} className={`flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left text-sm transition ${selected === c.id ? 'border-volt-400 bg-volt-500/10' : 'border-white/[0.06] hover:border-white/20'}`}>
                <span className="text-white">{c.label.en}</span>
                <span className="text-xs" style={{ color: c.status === 'critical' ? '#ff3b4e' : c.status === 'warning' ? '#ff9f2e' : c.status === 'ok' ? '#2fd27b' : '#7c8594' }}>
                  {c.status === 'ok' ? 'No anomaly flagged' : c.status === 'not_evaluated' ? 'Not evaluated' : c.status}</span></button></li>))}</ul>
          </Card>
          <Card>
            <p className="eyebrow mb-3">Report</p>
            {d.report && <p className="mb-3 text-sm text-steel-300">Reference <b className="text-white">{d.report.reference}</b></p>}
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => withReport((rid, ref) => downloadPdf(rid, ref))} disabled={busy}>{d.report ? <><Download size={15} />Download PDF</> : <><FileText size={15} />Generate PDF</>}</Button>
              <Button variant="ghost" onClick={() => withReport((rid) => printPdf(rid))} disabled={busy}><Printer size={15} />Print</Button>
              {d.report && <Link to={`/reports?report=${d.report.id}`}><Button variant="ghost">QR & verification</Button></Link>}
            </div>
            {msg && <p role="alert" className="mt-2 text-sm text-crit">{msg}</p>}
          </Card>
        </div>
      </div>

      {d.dtc_codes.length > 0 && (
        <Card><p className="eyebrow mb-3">Diagnostic trouble codes</p>
          <ul className="grid gap-2 md:grid-cols-2">{d.dtc_codes.map((c) => (
            <li key={c.code} className="flex items-center gap-3 rounded-xl border border-white/[0.06] px-3 py-2"><span className="readout rounded-md bg-white/10 px-2 py-0.5 text-sm text-white">{c.code}</span>
              <span className="text-sm text-steel-200">{c.description?.en ?? 'Not in the generic dictionary — consult manufacturer data.'}</span></li>))}</ul></Card>
      )}

      <section className="space-y-4">
        <div className="flex items-center gap-3"><h2 className="text-lg font-semibold text-white">Detected anomalies</h2><SeverityBadge severity={d.severity} /></div>
        {ai.faults.length === 0 ? <Card><p className="text-sm text-steel-300">No anomaly flagged by the analysis on the evaluated parameters. This does not prove the vehicle is fault-free.</p></Card>
          : ai.faults.map((f) => <FaultCard key={f.id} fault={f} />)}
      </section>

      <section><h2 className="mb-3 text-lg font-semibold text-white">Sensor evidence</h2>
        <SensorCards samples={d.samples} recorded={v.spec.supported_parameters.recorded} stats={d.sensor_summary} /></section>

      <Card className="border-warn/25"><p className="eyebrow mb-2 !text-warn">Limitations</p>
        <ul className="list-disc space-y-1 pl-4 text-sm text-steel-300">{ai.limitations.map((l, i) => <li key={i}>{l.en}</li>)}</ul></Card>
    </div>
  )
}
