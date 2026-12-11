import { Card } from '@/components/ui'
import type { SimSnapshot } from './simulator.types'

function Gauge({ label, value, min, max, unit, warn, crit }: { label: string; value: number; min: number; max: number; unit: string; warn?: number; crit?: number }) {
  const pct = Math.max(0, Math.min(1, (value - min) / (max - min)))
  const angle = -120 + pct * 240
  const color = crit != null && value >= crit ? '#ff5a5a' : warn != null && value >= warn ? '#ffb347' : '#58d5ff'
  const r = 44
  const c = 2 * Math.PI * r
  const arc = c * (240 / 360)
  const dash = arc * pct
  return (
    <div className="flex flex-col items-center rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
      <svg viewBox="0 0 120 90" className="w-full max-w-[140px]">
        <g transform="translate(60,60)">
          <circle r={r} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="8" strokeDasharray={`${arc} ${c}`} strokeDashoffset={-c * (60/360)} strokeLinecap="round" transform="rotate(150)" />
          <circle r={r} fill="none" stroke={color} strokeWidth="8" strokeDasharray={`${dash} ${c}`} strokeDashoffset={-c * (60/360)} strokeLinecap="round" transform="rotate(150)" style={{ filter: `drop-shadow(0 0 6px ${color})` }} />
          <line x1="0" y1="0" x2="0" y2={-r + 10} stroke="white" strokeWidth="2.5" strokeLinecap="round" transform={`rotate(${angle})`} />
          <circle r="4" fill="white" />
        </g>
      </svg>
      <div className="readout -mt-2 text-lg text-white">{Math.round(value)} <span className="text-[10px] text-steel-400">{unit}</span></div>
      <div className="mt-0.5 text-[10px] tracking-widest text-steel-400 uppercase">{label}</div>
    </div>
  )
}

export function TelemetryDashboard({ snap }: { snap: SimSnapshot }) {
  const t = snap.telemetry
  const statusColor = snap.status === 'CRITICAL' ? 'text-crit border-crit/40 bg-crit/10' : snap.status === 'WARNING' ? 'text-warn border-warn/40 bg-warn/10' : 'text-ok border-ok/30 bg-ok/10'
  return (
    <Card className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="eyebrow">Telemetry dashboard</p>
        <span className={`rounded-full border px-3 py-1 text-[10px] font-bold tracking-widest ${statusColor}`}>ENGINE: {snap.status}</span>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Gauge label="Speed" value={t.speedKmh} min={0} max={180} unit="km/h" warn={140} crit={170} />
        <Gauge label="RPM" value={t.rpm} min={0} max={7000} unit="rpm" warn={5500} crit={6500} />
        <Gauge label="Coolant" value={t.coolantTempC} min={40} max={130} unit="°C" warn={105} crit={115} />
        <Gauge label="Load" value={t.engineLoadPct} min={0} max={100} unit="%" warn={85} crit={95} />
      </div>
      <div className="grid grid-cols-2 gap-2 text-[11px] md:grid-cols-5">
        {[
          ['Fuel Pressure', `${t.fuelPressureKpa.toFixed(0)} kPa`],
          ['MAF', `${t.mafGps.toFixed(2)} g/s`],
          ['MAP', `${t.mapKpa.toFixed(1)} kPa`],
          ['Throttle', `${t.throttlePct.toFixed(1)} %`],
          ['O2 B1S1', t.o2B1s1V == null ? '-' : `${t.o2B1s1V.toFixed(3)} V`],
          ['O2 B1S2', t.o2B1s2V == null ? '-' : `${t.o2B1s2V.toFixed(3)} V`],
          ['Distance', `${(snap.distanceM/1000).toFixed(2)} km`],
          ['Elapsed', `${Math.round(snap.elapsedS)} s`],
          ['Active DTCs', snap.dtcs.length ? snap.dtcs.join(', ') : 'None'],
          ['Phase', snap.phase.toUpperCase()],
        ].map(([k,v]) => (
          <div key={k} className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-2.5 py-2">
            <div className="text-steel-400">{k}</div>
            <div className="readout mt-0.5 text-sm text-white truncate">{v}</div>
          </div>
        ))}
      </div>
    </Card>
  )
}
