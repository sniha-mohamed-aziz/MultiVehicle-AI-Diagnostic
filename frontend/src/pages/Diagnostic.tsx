import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CheckCircle2, Loader2, Play, RotateCcw, X } from 'lucide-react'
import { api } from '@/services/api'
import { useAsync } from '@/hooks/common'
import { useApp } from '@/store/app'
import { useDiagnosticRun } from '@/hooks/useDiagnosticRun'
import { useDevices } from '@/hooks/useDevices'
import { VehicleViewer } from '@/components/vehicle3d/VehicleViewer'
import { ComponentInspector, SensorCards, statusesOf } from '@/components/diag'
import { Button, Card, DemoBadge, EmptyState, ErrorState, PageHeader, SeverityBadge, Skeleton, SourceBadge, ModelBadge } from '@/components/ui'
import { SENSOR_META, sourceOfDeviceKind, vehicleLabel } from '@/lib/domain'
import type { ComponentId } from '@/types/api'
import type { PresetName } from '@/components/vehicle3d/constants'

const STEPS = [
  { id: 'acquiring', label: 'Acquire readings', hint: 'Reading sensor values from the selected source' },
  { id: 'analyzing', label: 'Analyze', hint: 'Backend DEMO rule engine is evaluating the samples' },
  { id: 'complete', label: 'Results', hint: 'Stored result received' },
] as const

export default function Diagnostic() {
  const [params] = useSearchParams()
  const { activeVehicleId, setActiveVehicleId } = useApp()
  const vehicles = useAsync(() => api.vehicles({ limit: 100 }), [])
  const scenarios = useAsync(() => api.scenarios(), [])
  const run = useDiagnosticRun()

  const [vehicleId, setVehicleId] = useState<number | ''>(Number(params.get('vehicle')) || activeVehicleId || '')
  const [scenario, setScenario] = useState('normal')
  const [mode, setMode] = useState<'simulated' | 'device'>('simulated')
  const [deviceId, setDeviceId] = useState('')
  const { devices, error: devicesError } = useDevices(mode === 'device')
  const device = devices.find((d) => d.device_id === deviceId) ?? null
  useEffect(() => { if (mode === 'device' && !deviceId && devices.length) setDeviceId(devices[0].device_id) }, [mode, deviceId, devices])
  const [dtcInput, setDtcInput] = useState('')
  const [dtcs, setDtcs] = useState<string[]>([])
  const [dtcErr, setDtcErr] = useState('')
  const [selected, setSelected] = useState<ComponentId | null>(null)
  const [camReq, setCamReq] = useState<{ name: PresetName; nonce: number } | undefined>()

  const list = vehicles.data?.items ?? []
  useEffect(() => { if (vehicleId === '' && list.length) setVehicleId(list[0].id) }, [list, vehicleId])
  const vehicle = list.find((v) => v.id === vehicleId) ?? null
  const available = useMemo(() => (scenarios.data ?? []).filter((s) => !vehicle || s.fuel_types.includes(vehicle.spec.fuel_type)), [scenarios.data, vehicle])
  useEffect(() => { if (available.length && !available.some((s) => s.id === scenario)) setScenario(available[0].id) }, [available, scenario])

  const busy = run.phase === 'acquiring' || run.phase === 'analyzing'
  const result = run.result
  const lastSample = run.samples[run.samples.length - 1]

  const addDtc = () => {
    const c = dtcInput.trim().toUpperCase()
    if (!c) return
    if (!/^[PCBU][0-3][0-9A-F]{3}$/.test(c)) { setDtcErr('Format like P0217 (letter P/C/B/U + 4 hex digits).'); return }
    setDtcErr('')
    if (!dtcs.includes(c)) setDtcs([...dtcs, c])
    setDtcInput('')
  }
  const start = () => {
    if (!vehicle) return
    setSelected(null); setActiveVehicleId(vehicle.id)
    setCamReq({ name: 'scan', nonce: Date.now() })
    if (mode === 'device') { if (device) void run.startFromDevice({ vehicle, deviceId: device.device_id }); return }
    void run.start({ vehicle, scenario, dtcCodes: dtcs })
  }

  const chartData = run.samples.map((s, i) => ({ i: i + 1, rpm: s.rpm ?? null, coolant: s.coolant_temp_c ?? null }))
  const sourceLabel = mode === 'device' ? (result?.data_source ?? sourceOfDeviceKind(device?.kind)) : 'simulated'

  return (
    <div>
      <PageHeader eyebrow="Step 3 · Diagnostic" title={busy ? 'Diagnostic in progress' : 'Engine diagnostic'}
        subtitle={mode === 'device'
          ? 'Readings come from a SIMULATED live stream (Wokwi virtual ECU or software OBD emulator) pushed by a local gateway and are analysed by the active AI provider.'
          : 'Readings are SIMULATED by the backend and analysed by the active AI provider. The scan animation follows the real run state.'}
        actions={<><SourceBadge source={sourceLabel} />{result?.ai_result.mode === 'MODEL' ? <ModelBadge /> : <DemoBadge>{result ? 'DEMO ANALYSIS' : 'AI: DEMO OR ML'}</DemoBadge>}</>} />

      {vehicles.error && <ErrorState error={vehicles.error} onRetry={vehicles.reload} />}
      {vehicles.loading && !vehicles.data && <Skeleton className="h-96" />}
      {vehicles.data && list.length === 0 && (
        <EmptyState title="No registered vehicle" text="Select and register a vehicle before running a diagnostic." action={<Link to="/vehicles"><Button>Select a vehicle</Button></Link>} />
      )}

      {list.length > 0 && (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(340px,1fr)]">
          <div className="space-y-5">
            <VehicleViewer visual={vehicle?.spec.visual ?? null} vehicleName={vehicle ? vehicleLabel({ brand: vehicle.spec.brand, model: vehicle.spec.model }) : null}
              statuses={statusesOf(result?.ai_result)} reveal={run.phase === 'complete'} recorded={vehicle?.spec.supported_parameters.recorded}
              phase={run.phase} progress={run.progress} acquired={run.samples.length} selected={selected} onSelect={setSelected}
              presetRequest={camReq} className="h-[420px] md:h-[540px]" />

            {/* Status rail: each step reflects the true state of the run */}
            <Card>
              <ol className="grid gap-3 md:grid-cols-3" aria-label="Diagnostic progress">
                {STEPS.map((s, idx) => {
                  const order = ['idle', 'acquiring', 'analyzing', 'complete']
                  const cur = order.indexOf(run.phase)
                  const mine = idx + 1
                  const done = cur > mine || run.phase === 'complete'
                  const active = cur === mine && run.phase !== 'complete'
                  return (
                    <li key={s.id} className={`rounded-xl border p-3 transition ${active ? 'border-volt-400/60 bg-volt-500/10' : done ? 'border-ok/30 bg-ok/[0.06]' : 'border-white/[0.07]'}`}>
                      <div className="flex items-center gap-2 text-sm font-semibold text-white">
                        {done ? <CheckCircle2 size={16} className="text-ok" /> : active ? <Loader2 size={16} className="animate-spin text-volt-400" /> : <span className="h-4 w-4 rounded-full border border-white/20" />}
                        {s.label}
                      </div>
                      <p className="mt-1 text-[11px] text-steel-400">{s.id === 'acquiring' && run.phase !== 'idle' ? `${run.samples.length} / ${run.target} samples received` : s.hint}</p>
                      {s.id === 'acquiring' && run.phase !== 'idle' && (
                        <div className="mt-2 h-1 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-volt-400 transition-[width] duration-300" style={{ width: `${run.progress * 100}%` }} /></div>
                      )}
                      {s.id === 'analyzing' && run.phase === 'analyzing' && <div className="mt-2 h-1 overflow-hidden rounded-full bg-white/10"><div className="h-full w-1/3 animate-pulse rounded-full bg-volt-400" /></div>}
                    </li>
                  )
                })}
              </ol>
              {run.phase === 'error' && <p role="alert" className="mt-3 text-sm text-crit">{run.error}</p>}
            </Card>

            {chartData.length > 0 && (
              <Card>
                <p className="eyebrow mb-3">Live signal · RPM and coolant temperature <span className="ml-2 text-volt-300">{mode === 'device' ? 'DEVICE STREAM' : 'SIMULATED'}</span></p>
                <div className="h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData} margin={{ left: -12, right: 8, top: 6 }}>
                      <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                      <XAxis dataKey="i" tick={{ fill: '#7c8594', fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis yAxisId="l" tick={{ fill: '#7c8594', fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis yAxisId="r" orientation="right" domain={['dataMin - 5', 'dataMax + 5']} tick={{ fill: '#7c8594', fontSize: 11 }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ background: '#0e1013', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 12, fontSize: 12 }} />
                      <Line yAxisId="l" type="monotone" dataKey="rpm" name="RPM" stroke="#2d8cff" strokeWidth={2} dot={false} isAnimationActive={false} />
                      <Line yAxisId="r" type="monotone" dataKey="coolant" name="Coolant °C" stroke="#ff9f2e" strokeWidth={2} dot={false} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            )}
          </div>

          <div className="space-y-5">
            <Card>
              <p className="eyebrow mb-3">Configuration</p>
              <label className="block"><span className="eyebrow mb-1.5 block">Vehicle</span>
                <select className="field" value={vehicleId} disabled={busy} onChange={(e) => { setVehicleId(Number(e.target.value)); run.reset() }}>
                  {list.map((v) => <option key={v.id} value={v.id}>{vehicleLabel({ brand: v.spec.brand, model: v.spec.model, year: v.manufacturing_year })} · {v.matricule}{v.is_demo ? ' (DEMO)' : ''}</option>)}
                </select></label>
              <fieldset className="mt-4" disabled={busy}>
                <legend className="eyebrow mb-1.5">Data source</legend>
                <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Data source">
                  {([['simulated', 'Simulated (backend)'], ['device', 'Live simulation (Wokwi / OBD emu.)']] as const).map(([id, label]) => (
                    <button key={id} type="button" role="radio" aria-checked={mode === id} onClick={() => { setMode(id); run.reset() }}
                      className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${mode === id ? 'border-volt-400/60 bg-volt-500/10 text-white' : 'border-white/10 text-steel-300'}`}>{label}</button>
                  ))}
                </div>
              </fieldset>
              {mode === 'device' && (
                <div className="mt-4">
                  <span className="eyebrow mb-1.5 block">Device</span>
                  {devices.length === 0 ? (
                    <p className="rounded-xl border border-dashed border-white/10 p-3 text-xs text-steel-400">
                      {devicesError ? `Cannot list devices: ${devicesError}` : 'No device has streamed data yet. Start the Wokwi simulation and `scripts/ecu_gateway.py`, or the OBD emulator + `scripts/obd_gateway.py` (see README).'}
                    </p>
                  ) : (
                    <select className="field" value={deviceId} onChange={(e) => { setDeviceId(e.target.value); run.reset() }} disabled={busy}>
                      {devices.map((d) => <option key={d.device_id} value={d.device_id}>{d.device_id} · {d.kind} · {d.online ? 'online' : 'offline'}</option>)}
                    </select>
                  )}
                  {device && (
                    <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                      <dt className="text-steel-400">Link</dt><dd className={`text-right ${device.online ? 'text-ok' : 'text-crit'}`}>{device.online ? 'streaming' : `offline (${device.seconds_since_last ?? '?'} s)`}</dd>
                      <dt className="text-steel-400">Samples buffered</dt><dd className="readout text-right text-white">{device.samples_buffered}</dd>
                      <dt className="text-steel-400">Stored DTC</dt><dd className="readout text-right text-white">{device.dtc.length ? device.dtc.join(', ') : 'none'}</dd>
                      <dt className="text-steel-400">Pending DTC</dt><dd className="readout text-right text-white">{device.pending_dtc.length ? device.pending_dtc.join(', ') : 'none'}</dd>
                      <dt className="text-steel-400">MIL</dt><dd className="text-right text-white">{device.mil == null ? '—' : device.mil ? 'on' : 'off'}</dd>
                    </dl>
                  )}
                  <p className="mt-2 text-[11px] text-steel-400">DTCs and readings are taken from the device. The last 60 samples are analysed.</p>
                </div>
              )}
              {mode === 'simulated' && <label className="mt-4 block"><span className="eyebrow mb-1.5 block">Simulated operating condition</span>
                <select className="field" value={scenario} disabled={busy} onChange={(e) => setScenario(e.target.value)}>
                  {available.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                </select>
                <span className="mt-1 block text-[11px] text-steel-400">{available.find((s) => s.id === scenario)?.description}</span></label>}
              {mode === 'simulated' && <div className="mt-4">
                <span className="eyebrow mb-1.5 block">DTC codes (optional)</span>
                <div className="flex gap-2">
                  <input className="field uppercase" placeholder="P0217" value={dtcInput} maxLength={5} disabled={busy} onChange={(e) => setDtcInput(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addDtc())} aria-invalid={!!dtcErr} />
                  <Button variant="ghost" type="button" onClick={addDtc} disabled={busy}>Add</Button>
                </div>
                {dtcErr && <p role="alert" className="mt-1 text-xs text-crit">{dtcErr}</p>}
                <div className="mt-2 flex flex-wrap gap-1.5">{dtcs.map((c) => (
                  <span key={c} className="flex items-center gap-1 rounded-full border border-white/15 px-2.5 py-1 text-xs text-white">{c}
                    <button aria-label={`Remove ${c}`} onClick={() => setDtcs(dtcs.filter((x) => x !== c))} disabled={busy}><X size={12} /></button></span>))}</div>
                <p className="mt-1 text-[11px] text-steel-400">Entered manually. Codes are not read from the vehicle.</p>
              </div>}
              <div className="mt-5 flex gap-2">
                <Button className="flex-1" onClick={start} disabled={!vehicle || busy || (mode === 'device' && !device)}>{busy ? <><Loader2 size={16} className="animate-spin" />Running…</> : <><Play size={16} />Start diagnostic</>}</Button>
                {run.phase !== 'idle' && !busy && <Button variant="ghost" onClick={() => { run.reset(); setSelected(null) }} aria-label="Reset"><RotateCcw size={16} /></Button>}
              </div>
            </Card>

            <Card>
              <div className="mb-3 flex items-center justify-between"><p className="eyebrow">Live readings</p><SourceBadge source={sourceLabel} /></div>
              {lastSample && vehicle ? (
                <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                  {vehicle.spec.supported_parameters.recorded.map((k) => (
                    <div key={k} className="flex items-baseline justify-between border-b border-white/[0.05] pb-1.5"><dt className="text-steel-400">{SENSOR_META[k].short}</dt>
                      <dd className="readout text-white">{lastSample[k] == null ? '—' : Number(lastSample[k]).toFixed(SENSOR_META[k].decimals)} <span className="text-[10px] text-steel-400">{SENSOR_META[k].unit}</span></dd></div>
                  ))}
                </dl>
              ) : <p className="text-sm text-steel-400">No readings yet. Start a diagnostic to receive values.</p>}
            </Card>

            <Card>
              <p className="eyebrow mb-3">Component inspector</p>
              <ComponentInspector id={selected} diagnostic={result} />
            </Card>

            {result && (
              <Card className="border-volt-400/30">
                <div className="flex items-center justify-between"><p className="eyebrow">Result ready</p><SeverityBadge severity={result.severity} /></div>
                <p className="mt-2 text-sm text-steel-200">{result.ai_result.summary.en}</p>
                <Link to={`/results/${result.id}`}><Button className="mt-4 w-full">Open full results</Button></Link>
              </Card>
            )}
          </div>

          {result && vehicle && (
            <div className="xl:col-span-2"><SensorCards samples={result.samples} recorded={vehicle.spec.supported_parameters.recorded} stats={result.sensor_summary} /></div>
          )}
        </div>
      )}
    </div>
  )
}
