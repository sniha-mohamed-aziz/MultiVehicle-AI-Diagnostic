import type { AccountStatus, Role } from '@/types/api'

const ROLE: Record<string, { label: string; color: string }> = {
  admin: { label: 'Administrator', color: '#58a6ff' }, technician: { label: 'Technician', color: '#9fb0c8' },
  operator: { label: 'Operator (dev)', color: '#f5a524' }, viewer: { label: 'Viewer (dev)', color: '#f5a524' },
}
const STATUS: Record<AccountStatus, { label: string; color: string }> = {
  active: { label: 'Active', color: '#22c55e' }, pending: { label: 'Pending approval', color: '#f5a524' }, disabled: { label: 'Disabled', color: '#ef4444' },
}

function Pill({ label, color }: { label: string; color: string }) {
  return <span className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold" style={{ color, background: `${color}1c`, border: `1px solid ${color}44` }}>{label}</span>
}
export const RoleBadge = ({ role }: { role: Role }) => <Pill {...(ROLE[role] ?? { label: role, color: '#9fb0c8' })} />
export const StatusBadge = ({ status }: { status: AccountStatus }) => <Pill {...STATUS[status]} />
