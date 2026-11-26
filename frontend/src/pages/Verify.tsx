import { Link, useParams } from 'react-router-dom'
import { api, ApiError } from '@/services/api'
import { useAsync } from '@/hooks/common'
import { Logo } from '@/components/layout/AppShell'
import { VerifyCard } from '@/components/VerifyResult'
import { Skeleton } from '@/components/ui'

/** Public page opened from the QR code. No sidebar, no API key, no personal data. */
export default function Verify() {
  const { code = '' } = useParams()
  const { data, error, loading } = useAsync(() => api.verify(code), [code])
  const notFound = error instanceof ApiError && error.status === 404
  return (
    <div className="mx-auto flex min-h-dvh max-w-xl flex-col px-4 py-8">
      <Logo />
      <h1 className="title-xl mt-10 text-3xl text-white">Report verification</h1>
      <div className="mt-6">
        {loading && <Skeleton className="h-64" />}
        {data && <VerifyCard r={data} />}
        {error && (
          <div className="rounded-2xl border border-crit/40 bg-crit/10 p-5 text-crit">
            <p className="text-xl font-semibold">{notFound ? 'No matching report' : 'Verification unavailable'}</p>
            <p className="mt-1 text-sm text-steel-200">{notFound ? 'This code does not match any issued report. It may be mistyped or forged.' : error.message}</p>
          </div>
        )}
      </div>
      <Link to="/" className="mt-8 text-sm text-volt-300 hover:text-volt-400">Open AutoDiag Pro</Link>
    </div>
  )
}
