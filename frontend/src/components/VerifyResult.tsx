import { CheckCircle2, ShieldAlert, XCircle } from 'lucide-react'
import type { VerifyResult } from '@/types/api'
import { DemoBadge, SeverityBadge, SourceBadge } from '@/components/ui'
import { formatDate } from '@/lib/domain'

export function VerifyCard({ r }: { r: VerifyResult }) {
  const ok = r.valid
  const color = ok ? '#2fd27b' : '#ff3b4e'
  const Icon = ok ? CheckCircle2 : r.integrity === 'file_missing' ? ShieldAlert : XCircle
  const title = ok ? 'Report authentic' : r.integrity === 'mismatch' ? 'Report modified' : 'Report file unavailable'
  const text = ok ? 'This report exists and its stored file matches the original.' : r.integrity === 'mismatch' ? 'The stored file does not match the original that was issued. Do not rely on it.' : 'The original file can no longer be checked.'
  return (
    <div className="rounded-2xl border p-5" style={{ borderColor: `${color}55`, background: `linear-gradient(160deg, ${color}1c, transparent)` }}>
      <div className="flex items-center gap-3" style={{ color }}><Icon size={34} /><div><p className="text-xl font-semibold">{title}</p><p className="text-xs text-steel-300">{text}</p></div></div>
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
        <dt className="text-steel-400">Reference</dt><dd className="text-right font-medium text-white">{r.reference}</dd>
        <dt className="text-steel-400">Issued</dt><dd className="text-right text-white">{formatDate(r.issued_at)}</dd>
        <dt className="text-steel-400">Vehicle</dt><dd className="text-right text-white">{r.vehicle_brand} {r.vehicle_model} · {r.vehicle_year}</dd>
        <dt className="text-steel-400">Severity</dt><dd className="flex justify-end"><SeverityBadge severity={r.severity} /></dd>
        <dt className="text-steel-400">Data source</dt><dd className="flex justify-end"><SourceBadge source={r.data_source} /></dd>
        <dt className="text-steel-400">Analysis</dt><dd className="flex justify-end">{r.analysis_mode === 'DEMO' ? <DemoBadge>DEMO ANALYSIS</DemoBadge> : <span className="text-white">{r.analysis_mode}</span>}</dd>
      </dl>
      <p className="mt-4 text-[11px] text-steel-400">This page intentionally shows no personal data (no owner name, CIN, registration number or VIN).</p>
    </div>
  )
}
