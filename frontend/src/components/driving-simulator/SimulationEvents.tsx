import { Card } from '@/components/ui'
import type { SimEvent } from './simulator.types'

export function SimulationEvents({ events }: { events: SimEvent[] }) {
  return (
    <Card className="space-y-3">
      <p className="eyebrow">Event log</p>
      <div className="max-h-64 overflow-auto pr-1">
        <ul className="space-y-1.5">
          {events.map((e) => (
            <li key={e.id} className="flex items-start gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-2.5 py-2 text-[11px]">
              <span className="mt-0.5 h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: e.level === 'crit' ? '#ff5a5a' : e.level === 'warn' ? '#ffb347' : '#58d5ff' }} />
              <span className="w-20 shrink-0 text-steel-500">{e.at}</span>
              <span className={e.level === 'crit' ? 'text-red-200' : e.level === 'warn' ? 'text-amber-100' : 'text-steel-200'}>{e.message}</span>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  )
}
