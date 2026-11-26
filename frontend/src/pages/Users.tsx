import { useState } from 'react'
import { Check, Ban, RotateCcw, ShieldCheck } from 'lucide-react'
import { Card, EmptyState, ErrorState, PageHeader, Skeleton, Button } from '@/components/ui'
import { RoleBadge, StatusBadge } from '@/components/auth/badges'
import { useAuth } from '@/components/auth/AuthProvider'
import { useAsync } from '@/hooks/common'
import { api } from '@/services/api'
import type { AccountStatus, AdminUser } from '@/types/api'

type Filter = 'all' | AccountStatus
const FILTERS: Filter[] = ['all', 'pending', 'active', 'disabled']
const fmt = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : '—')

export default function Users() {
  const { profile } = useAuth()
  const users = useAsync(() => api.adminUsers(), [])
  const activity = useAsync(() => api.adminActivity(25), [])
  const [filter, setFilter] = useState<Filter>('all')
  const [busy, setBusy] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)

  const act = async (u: AdminUser, body: { role?: 'admin' | 'technician'; status?: 'active' | 'disabled' }, confirmText?: string) => {
    if (confirmText && !window.confirm(confirmText)) return
    setBusy(u.uid); setMsg(null)
    try { await api.adminPatchUser(u.uid, body); users.reload(); activity.reload() } catch (e) { setMsg((e as Error).message) } finally { setBusy(null) }
  }

  const list = (users.data ?? []).filter((u) => filter === 'all' || u.status === filter)
  const pending = (users.data ?? []).filter((u) => u.status === 'pending').length

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Administration" title="Users" subtitle="Approve new registrations, assign roles and disable accounts. Changes apply the next time the user's session refreshes (immediately for disabled accounts)." />
      <div role="tablist" aria-label="Filter by status" className="inline-flex rounded-full border border-white/10 p-1">
        {FILTERS.map((f) => (
          <button key={f} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}
            className={`rounded-full px-4 py-1.5 text-sm capitalize transition ${filter === f ? 'bg-volt-500 text-white' : 'text-steel-300 hover:text-white'}`}>
            {f}{f === 'pending' && pending > 0 ? ` (${pending})` : ''}
          </button>
        ))}
      </div>
      {msg && <p role="alert" className="rounded-xl border border-crit/40 bg-crit/10 px-3 py-2 text-sm text-crit">{msg}</p>}

      {users.loading && !users.data && <Skeleton className="h-64" />}
      {users.error && <ErrorState error={users.error} onRetry={users.reload} />}
      {users.data && (list.length === 0 ? <EmptyState title="No accounts" text="No account matches this filter." /> : (
        <Card className="overflow-x-auto !p-0">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="eyebrow border-b border-white/[0.06]"><tr><th className="p-4">User</th><th>Role</th><th>Status</th><th>Created</th><th>Last sign-in</th><th className="pr-4 text-right">Actions</th></tr></thead>
            <tbody>
              {list.map((u) => {
                const me = u.uid === profile?.uid
                return (
                  <tr key={u.uid} className="border-b border-white/[0.04] last:border-0">
                    <td className="p-4"><p className="font-medium text-white">{u.display_name || '—'}</p><p className="text-xs text-steel-400">{u.email}</p></td>
                    <td><RoleBadge role={u.role} /></td>
                    <td><StatusBadge status={u.status} /></td>
                    <td className="text-steel-300">{fmt(u.created_at)}</td>
                    <td className="text-steel-300">{fmt(u.last_sign_in)}</td>
                    <td className="pr-4">
                      <div className="flex flex-wrap justify-end gap-2">
                        {me ? <span className="text-xs text-steel-400">You</span> : (<>
                          {u.status === 'pending' && <Button className="!h-8 !px-3 text-xs" disabled={busy === u.uid} onClick={() => act(u, { status: 'active' })}><Check size={13} />Approve</Button>}
                          {u.status === 'active' && <Button variant="ghost" className="!h-8 !px-3 text-xs" disabled={busy === u.uid} onClick={() => act(u, { status: 'disabled' }, `Disable ${u.email}? They will be signed out.`)}><Ban size={13} />Disable</Button>}
                          {u.status === 'disabled' && <Button variant="ghost" className="!h-8 !px-3 text-xs" disabled={busy === u.uid} onClick={() => act(u, { status: 'active' })}><RotateCcw size={13} />Re-enable</Button>}
                          {u.role === 'technician'
                            ? <Button variant="ghost" className="!h-8 !px-3 text-xs" disabled={busy === u.uid} onClick={() => act(u, { role: 'admin' }, `Give ${u.email} full administrator access to ALL data?`)}><ShieldCheck size={13} />Make admin</Button>
                            : <Button variant="ghost" className="!h-8 !px-3 text-xs" disabled={busy === u.uid} onClick={() => act(u, { role: 'technician' }, `Remove administrator rights from ${u.email}?`)}>Make technician</Button>}
                        </>)}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Card>
      ))}

      <Card>
        <p className="mb-3 font-semibold text-white">Recent activity</p>
        {activity.data && activity.data.length > 0 ? (
          <ul className="divide-y divide-white/[0.05] text-sm">
            {activity.data.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span className="text-steel-200"><b className="text-white">{a.actor_name || a.uid}</b> · {a.action}{a.entity_type ? ` · ${a.entity_type} ${a.entity_id}` : ''}</span>
                <time className="text-xs text-steel-400" dateTime={a.created_at}>{new Date(a.created_at).toLocaleString()}</time>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-steel-400">{activity.loading ? 'Loading…' : 'No activity yet.'}</p>}
      </Card>
    </div>
  )
}
