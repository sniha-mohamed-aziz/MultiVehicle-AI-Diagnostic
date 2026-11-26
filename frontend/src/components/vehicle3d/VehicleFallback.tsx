import type { ComponentId, ComponentStatus } from '@/types/api'
import { COLORS } from '@/lib/domain'

const ZONES: Record<ComponentId, { cx: number; cy: number; label: string }> = {
  cooling: { cx: 505, cy: 150, label: 'Cooling' },
  engine: { cx: 440, cy: 150, label: 'Engine' },
  intake: { cx: 395, cy: 118, label: 'Intake' },
  ecu: { cx: 360, cy: 132, label: 'ECU' },
  fuel: { cx: 120, cy: 160, label: 'Fuel' },
  exhaust: { cx: 250, cy: 208, label: 'Exhaust' },
}

/** Static 2D schematic used when WebGL is unavailable or the 3D module is still loading. */
export function VehicleFallback({ statuses, reveal, selected, onSelect, genericNote }: {
  statuses: Partial<Record<ComponentId, ComponentStatus>>; reveal: boolean; selected: ComponentId | null
  onSelect: (id: ComponentId) => void; genericNote?: boolean
}) {
  const col = (id: ComponentId) => {
    const s = statuses[id]
    if (!reveal || !s || s === 'not_evaluated') return '#3b6fb8'
    return s === 'critical' ? COLORS.red : s === 'warning' ? COLORS.orange : COLORS.green
  }
  return (
    <svg viewBox="0 0 620 280" role="img" aria-label="Schematic side view of a generic reference vehicle with engine components" className="h-full w-full">
      <defs>
        <linearGradient id="fb-body" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2b313b" /><stop offset="1" stopColor="#12151a" /></linearGradient>
      </defs>
      <ellipse cx="310" cy="236" rx="260" ry="12" fill="#000" opacity=".5" />
      <path d="M60 196 C58 170 70 150 120 142 L205 138 C240 100 280 84 335 84 L395 86 C430 100 450 126 478 134 L540 142 C566 150 574 170 572 196 Z"
        fill="url(#fb-body)" stroke="#4a5160" strokeWidth="1.5" />
      <path d="M232 138 C256 106 288 96 335 96 L390 98 C414 108 430 124 446 136 Z" fill="#06080c" stroke="#3a414d" />
      {[170, 470].map((x) => (<g key={x}><circle cx={x} cy="198" r="34" fill="#0b0c0e" stroke="#3a414d" strokeWidth="2" /><circle cx={x} cy="198" r="19" fill="#aeb6c4" opacity=".7" /></g>))}
      {(Object.keys(ZONES) as ComponentId[]).map((id) => {
        const z = ZONES[id]
        const c = col(id)
        return (
          <g key={id} onClick={() => onSelect(id)} style={{ cursor: 'pointer' }} role="button" tabIndex={0} aria-label={`${z.label} component`}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onSelect(id)}>
            <circle cx={z.cx} cy={z.cy} r={selected === id ? 17 : 12} fill={c} opacity={0.22} />
            <circle cx={z.cx} cy={z.cy} r={6} fill={c} />
            <text x={z.cx} y={z.cy - 20} textAnchor="middle" fontSize="11" fill="#a3abb8" fontFamily="Rajdhani, sans-serif" letterSpacing="1.5">{z.label.toUpperCase()}</text>
          </g>
        )
      })}
      {genericNote && <text x="310" y="266" textAnchor="middle" fontSize="11" fill="#7c8594">Generic reference schematic — not this vehicle's exact shape</text>}
    </svg>
  )
}
