import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Download, FileText, Printer, ScanSearch } from 'lucide-react'
import { api, ApiError } from '@/services/api'
import { useAsync } from '@/hooks/common'
import { downloadPdf, printPdf } from '@/lib/pdf'
import { Button, Card, DemoBadge, EmptyState, ErrorState, PageHeader, SeverityBadge, Skeleton } from '@/components/ui'
import { VerifyCard } from '@/components/VerifyResult'
import { formatDate } from '@/lib/domain'
import type { VerifyResult } from '@/types/api'

export default function Reports() {
  const [params, setParams] = useSearchParams()
  const { data, error, loading, reload } = useAsync(() => api.diagnostics({ limit: 50 }), [])
  const [sel, setSel] = useState<number | null>(null)       // diagnostic id
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [qr, setQr] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const [verified, setVerified] = useState<VerifyResult | null>(null)
  const [vErr, setVErr] = useState('')

  const items = data?.items ?? []
  useEffect(() => {
    const rid = Number(params.get('report'))
    const match = rid ? items.find((i) => i.report_id === rid) : null
    if (match) setSel(match.id)
    else if (sel === null && items.length) setSel(items[0].id)
  }, [items, params, sel])

  const current = items.find((i) => i.id === sel) ?? null
  const reportId = current?.report_id ?? null
  const rpt = useAsync(() => (reportId ? api.report(reportId) : Promise.resolve(null)), [reportId])

  useEffect(() => {
    let url: string | null = null, alive = true
    setQr(null)
    if (reportId) api.qrBlob(reportId).then((b) => { if (alive) { url = URL.createObjectURL(b); setQr(url) } }).catch(() => undefined)
    return () => { alive = false; if (url) URL.revokeObjectURL(url) }
  }, [reportId])

  const act = async (fn: (id: number, ref: string) => Promise<void>) => {
    if (!current) return
    setBusy(true); setMsg('')
    try {
      const r = reportId ? await api.report(reportId) : await api.generateReport(current.id)
      await fn(r.id, r.reference)
      if (!reportId) { reload(); setParams({ report: String(r.id) }) }
    } catch (e) { setMsg(e instanceof ApiError ? e.message : 'Action failed.') } finally { setBusy(false) }
  }

  const verify = async (e: React.FormEvent) => {
    e.preventDefault(); setVErr(''); setVerified(null)
    if (!code.trim()) { setVErr('Enter a verification code.'); return }
    try { setVerified(await api.verify(code.trim())) } catch (er) { setVErr(er instanceof ApiError && er.status === 404 ? 'No report matches this code.' : 'Verification failed.') }
  }

  return (
    <div>
      <PageHeader eyebrow="Documents" title="Reports" subtitle="French PDF reports with a QR code that opens a public verification page containing no personal data." />
      {error && <ErrorState error={error} onRetry={reload} />}
      {loading && !data && <Skeleton className="h-96" />}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <Card className="!p-0 overflow-hidden">
          <p className="eyebrow px-5 pt-5">Diagnostics</p>
          {items.length === 0 && !loading ? <div className="p-5"><EmptyState title="No diagnostics yet" text="Run a diagnostic first, then generate its report." /></div> : (
            <ul className="mt-3 max-h-[560px] divide-y divide-white/[0.05] overflow-y-auto">{items.map((i) => (
              <li key={i.id}><button onClick={() => { setSel(i.id); setMsg(''); setParams(i.report_id ? { report: String(i.report_id) } : {}) }}
                className={`flex w-full items-center justify-between gap-3 px-5 py-3 text-left transition ${sel === i.id ? 'bg-volt-500/10' : 'hover:bg-white/[0.03]'}`} aria-pressed={sel === i.id}>
                <div className="min-w-0"><p className="truncate text-sm font-medium text-white">{i.brand} {i.model} <span className="text-steel-400">· {i.matricule}</span></p>
                  <p className="text-xs text-steel-400">{formatDate(i.created_at)} · {i.report_reference ?? 'no report yet'}</p></div>
                <SeverityBadge severity={i.severity} /></button></li>))}</ul>)}
        </Card>

        <div className="space-y-5">
          <Card>
            <p className="eyebrow mb-3">Selected report</p>
            {!current ? <p className="text-sm text-steel-400">Select a diagnostic.</p> : (
              <div className="grid gap-5 sm:grid-cols-[1fr_auto]">
                <div>
                  <p className="text-lg font-semibold text-white">{current.brand} {current.model}</p>
                  <p className="text-sm text-steel-300">{rpt.data?.reference ?? 'Report not generated yet'}</p>
                  {current.is_demo && <div className="mt-2"><DemoBadge>DEMO RECORD</DemoBadge></div>}
                  {rpt.data && <p className="mt-3 break-all text-[11px] text-steel-400">Verification code: <b className="text-steel-100">{rpt.data.verification_code.match(/.{4}/g)?.join('-')}</b></p>}
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Button onClick={() => act(downloadPdf)} disabled={busy}>{reportId ? <><Download size={15} />Download PDF</> : <><FileText size={15} />Generate PDF</>}</Button>
                    <Button variant="ghost" onClick={() => act((id) => printPdf(id))} disabled={busy}><Printer size={15} />Print</Button>
                  </div>
                  {msg && <p role="alert" className="mt-2 text-sm text-crit">{msg}</p>}
                </div>
                <div className="flex h-40 w-40 items-center justify-center rounded-xl bg-white p-2">
                  {qr ? <img src={qr} alt="QR code linking to the public verification page" className="h-full w-full" /> : <span className="px-2 text-center text-xs text-ink-600">QR appears after generation</span>}
                </div>
              </div>
            )}
          </Card>

          <Card>
            <p className="eyebrow mb-3">Verify a report</p>
            <form onSubmit={verify} className="flex gap-2"><input className="field uppercase tracking-widest" placeholder="XXXX-XXXX-XXXX-XXXX" value={code} onChange={(e) => setCode(e.target.value)} aria-label="Verification code" autoComplete="off" />
              <Button type="submit"><ScanSearch size={16} />Verify</Button></form>
            {vErr && <p role="alert" className="mt-2 text-sm text-crit">{vErr}</p>}
            {verified && <div className="mt-4"><VerifyCard r={verified} /></div>}
          </Card>
        </div>
      </div>
    </div>
  )
}
