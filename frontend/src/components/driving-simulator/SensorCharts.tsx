import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card } from '@/components/ui'
import type { ChartPoint } from './simulator.types'

function MiniChart({ data, dataKey, color, label, unit }: { data: ChartPoint[]; dataKey: keyof ChartPoint; color: string; label: string; unit: string }) {
  return (
    <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
      <p className="eyebrow mb-2">{label} <span className="text-steel-400 normal-case tracking-normal">({unit})</span></p>
      <div className="h-36">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ left: -18, right: 8, top: 5, bottom: 0 }}>
            <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
            <XAxis dataKey="t" tick={{ fill: '#7c8594', fontSize: 10 }} axisLine={false} tickLine={false} />
            <YAxis tick={{ fill: '#7c8594', fontSize: 10 }} axisLine={false} tickLine={false} width={36} />
            <Tooltip contentStyle={{ background: '#0e1013', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 10, fontSize: 11 }} />
            <Line type="monotone" dataKey={dataKey} name={label} stroke={color} strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

export function SensorCharts({ history }: { history: ChartPoint[] }) {
  const data = history.slice(-120)
  return (
    <Card className="space-y-3">
      <p className="eyebrow">Live charts</p>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <MiniChart data={data} dataKey="rpm" color="#58d5ff" label="RPM" unit="rpm" />
        <MiniChart data={data} dataKey="temp" color="#ff9f5a" label="Température" unit="°C" />
        <MiniChart data={data} dataKey="speed" color="#7CFFB2" label="Vitesse" unit="km/h" />
        <MiniChart data={data} dataKey="load" color="#b59aff" label="Charge moteur" unit="%" />
      </div>
    </Card>
  )
}
