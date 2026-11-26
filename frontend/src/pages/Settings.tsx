import { useApp, type MotionPref, type QualityPref } from '@/store/app'
import { useAsync } from '@/hooks/common'
import { api } from '@/services/api'
import { Card, DemoBadge, PageHeader } from '@/components/ui'

function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: { v: T; l: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-full border border-white/10 p-1">
      {options.map((o) => <button key={o.v} role="radio" aria-checked={value === o.v} onClick={() => onChange(o.v)}
        className={`rounded-full px-4 py-1.5 text-sm transition ${value === o.v ? 'bg-volt-500 text-white' : 'text-steel-300 hover:text-white'}`}>{o.l}</button>)}
    </div>
  )
}

export default function Settings() {
  const { quality, motion, setQuality, setMotion } = useApp()
  const { data } = useAsync(() => api.health(), [])
  return (
    <div className="max-w-3xl space-y-5">
      <PageHeader eyebrow="Preferences" title="Settings" />
      <Card>
        <p className="font-semibold text-white">3D quality</p>
        <p className="mb-3 mt-1 text-sm text-steel-400">Auto picks a tier from your device and steps down automatically if the frame rate drops.</p>
        <Seg<QualityPref> label="3D quality" value={quality} onChange={setQuality} options={[{ v: 'auto', l: 'Auto' }, { v: 'high', l: 'High' }, { v: 'medium', l: 'Medium' }, { v: 'low', l: 'Low' }]} />
      </Card>
      <Card>
        <p className="font-semibold text-white">Motion</p>
        <p className="mb-3 mt-1 text-sm text-steel-400">System follows your OS "reduce motion" setting. Reduced motion disables auto-rotation, camera glides, scanning sweeps and pulses.</p>
        <Seg<MotionPref> label="Motion" value={motion} onChange={setMotion} options={[{ v: 'system', l: 'System' }, { v: 'reduce', l: 'Reduce' }, { v: 'full', l: 'Full' }]} />
      </Card>
      <Card>
        <p className="mb-3 font-semibold text-white">System status</p>
        {data ? (
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-steel-400">Environment</dt><dd className="text-right text-white">{data.environment}</dd>
            <dt className="text-steel-400">Database</dt><dd className="text-right text-white">{data.database}</dd>
            <dt className="text-steel-400">AI provider</dt><dd className="text-right text-white">{data.ai_provider} {data.ai_mode === 'DEMO' && <DemoBadge />}</dd>
            <dt className="text-steel-400">Authentication</dt><dd className="text-right text-white">{data.auth_mode === 'firebase' ? 'Firebase (ID tokens)' : 'API key (development only)'}</dd>
            <dt className="text-steel-400">Firebase</dt><dd className="text-right text-white">{data.firebase}</dd>
            <dt className="text-steel-400">Simulated data</dt><dd className="text-right text-white">{data.data_sources.simulated ? 'available' : 'off'}</dd>
            <dt className="text-steel-400">Dataset samples</dt><dd className="text-right text-white">{data.data_sources.dataset ? 'available' : 'not integrated'}</dd>
            <dt className="text-steel-400">Wokwi virtual ECU</dt><dd className="text-right text-white">{data.data_sources.wokwi ? 'ingestion enabled' : 'disabled (no DEVICE_TOKENS)'}</dd>
            <dt className="text-steel-400">OBD emulator</dt><dd className="text-right text-white">{data.data_sources.obd_emulator ? 'ingestion enabled' : 'disabled (no DEVICE_TOKENS)'}</dd>
          </dl>) : <p className="text-sm text-steel-400">Backend unreachable.</p>}
      </Card>
    </div>
  )
}
