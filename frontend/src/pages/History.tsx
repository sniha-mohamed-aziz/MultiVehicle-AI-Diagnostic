import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, FileText } from 'lucide-react'
import { api, ApiError } from '@/services/api'
import { useAsync } from '@/hooks/common'
import { downloadPdf } from '@/lib/pdf'
import { Button, Card, DemoBadge, EmptyState, ErrorState, PageHeader, SeverityBadge, Skeleton } from '@/components/ui'
import { formatDate } from '@/lib/domain'

const PAGE = 15

export default function History() {
  const [severity, setSeverity] = useState('')
  const [offset, setOffset] = useState(0)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [err, setErr] = useState('')
  const { data, error, loading, reload } = useAsync(() => api.diagnostics({ severity, limit: PAGE, offset }), [severity, offset])

  const pdf = async (diagId: number, reportId: number | null) => {
    setBusyId(diagId); setErr('')
    try {
      const r = reportId ? await api.report(reportId) : await api.generateReport(diagId)
      await downloadPdf(r.id, r.reference)
      if (!reportId) reload()
    } catch (e) { setErr(e instanceof ApiError ? e.message : 'PDF failed.') } finally { setBusyId(null) }
  }

  return (
    <div>
      <PageHeader eyebrow="Archive" title="Diagnostic history" subtitle="Every stored diagnostic session with its severity and report." actions={
        <select aria-label="Filter by severity" className="field !w-44" value={severity} onChange={(e) => { setSeverity(e.target.value); setOffset(0) }}>
          <option value="">All severities</option><option value="critical">Critical</option><option value="warning">Warning</option><option value="info">Information</option><option value="none">No anomaly</option>
        </select>} />
      {error && <ErrorState error={error} onRetry={reload} />}
      {loading && !data && <Skeleton className="h-80" />}
      {err && <p role="alert" className="mb-3 text-sm text-crit">{err}</p>}
      {data && data.items.length === 0 && <EmptyState title="No diagnostics" text={severity ? 'No session matches this filter.' : 'Run a diagnostic to start the history.'} />}
      {data && data.items.length > 0 && (
        <Card className="!p-0 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead><tr className="border-b border-white/[0.07]">{['Date', 'Vehicle', 'Status', 'Severity', 'Report', ''].map((h) => <th key={h} className="eyebrow px-5 py-3 font-semibold">{h}</th>)}</tr></thead>
              <tbody>{data.items.map((r) => (
                <tr key={r.id} className="border-b border-white/[0.04] transition hover:bg-white/[0.02]">
                  <td className="px-5 py-3 text-steel-200">{formatDate(r.created_at)}</td>
                  <td className="px-5 py-3"><Link to={`/results/${r.id}`} className="font-medium text-white hover:text-volt-300">{r.brand} {r.model}</Link><span className="block text-xs text-steel-400">{r.matricule} {r.is_demo && <DemoBadge />}</span></td>
                  <td className="px-5 py-3 capitalize text-steel-200">{r.status}</td>
                  <td className="px-5 py-3"><SeverityBadge severity={r.severity} /></td>
                  <td className="px-5 py-3 text-steel-300">{r.report_reference ?? <span className="text-steel-500">Not generated</span>}</td>
                  <td className="px-5 py-3 text-right"><Button variant="ghost" className="!h-9 !px-4 text-xs" disabled={busyId === r.id} onClick={() => pdf(r.id, r.report_id)}>
                    {r.report_id ? <><Download size={13} />PDF</> : <><FileText size={13} />Generate</>}</Button></td>
                </tr>))}</tbody>
            </table>
          </div>
          <div className="flex items-center justify-between px-5 py-3 text-xs text-steel-400">
            <span>{offset + 1}–{Math.min(offset + PAGE, data.total)} of {data.total}</span>
            <div className="flex gap-2"><Button variant="ghost" className="!h-8 !px-4 text-xs" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</Button>
              <Button variant="ghost" className="!h-8 !px-4 text-xs" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Next</Button></div>
          </div>
        </Card>
      )}
    </div>
  )
}
