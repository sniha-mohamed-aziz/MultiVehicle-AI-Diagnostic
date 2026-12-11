import { useEffect, useState } from 'react'
import { Radio, Wifi, WifiOff, RefreshCw } from 'lucide-react'
import { Card, Button } from '@/components/ui'
import { api } from '@/services/api'

type ObdStatus = { running: boolean; scenario: string; mode: string; diesel: boolean; device_id: string; extra_dtc: string[]; samples_sent: number; stored_dtc: string[]; last_error: string | null }
type WokwiStatus = { running: boolean; mode: string; faults: string[]; device_id: string; samples_sent: number; stored_dtc: string[]; pending_dtc: string[]; mil: boolean; last_error: string | null }
type Status = { obd: ObdStatus; wokwi: WokwiStatus; obd_scenarios: string[]; obd_modes: string[]; wokwi_modes: string[]; wokwi_faults: string[] }

const FALLBACK: Status = {
  obd: { running: false, scenario: 'normal', mode: 'idle', diesel: false, device_id: 'OBD-DASH-01', extra_dtc: [], samples_sent: 0, stored_dtc: [], last_error: null },
  wokwi: { running: false, mode: 'idle', faults: [], device_id: 'WOKWI-DASH-01', samples_sent: 0, stored_dtc: [], pending_dtc: [], mil: false, last_error: null },
  obd_scenarios: ['normal','overheating','lean_mixture','rough_idle'], obd_modes: ['idle','cruise'], wokwi_modes: ['idle','accel','cruise','decel'], wokwi_faults: ['P0300','P0171','P0115','P0101','P0217','P0120'],
}

export function SimulatorBridgePanel() {
  const [st, setSt] = useState<Status>(FALLBACK)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [obdScenario, setObdScenario] = useState('normal')
  const [obdMode, setObdMode] = useState('idle')
  const [obdDiesel, setObdDiesel] = useState(false)
  const [obdDevice, setObdDevice] = useState('OBD-DASH-01')
  const [wMode, setWMode] = useState('idle')
  const [wFaults, setWFaults] = useState<string[]>([])
  const [wDevice, setWDevice] = useState('WOKWI-DASH-01')

  const refresh = async () => {
    try { const s = await api.simControlStatus(); setSt(s); setErr(null);
      // sync local controls when not actively choosing? keep user edits; only sync on first load
    } catch (e: any) { setErr(e?.message || 'Cannot load simulator control status (backend restarted?).') }
  }
  useEffect(() => { void refresh(); const t = setInterval(refresh, 2000); return () => clearInterval(t) }, [])
  // sync once when real status arrives
  useEffect(() => { if (st.obd.samples_sent > 0 || st.obd.running) { setObdScenario(st.obd.scenario); setObdMode(st.obd.mode); setObdDiesel(st.obd.diesel); setObdDevice(st.obd.device_id) } }, [st.obd.running])
  useEffect(() => { if (st.wokwi.samples_sent > 0 || st.wokwi.running) { setWMode(st.wokwi.mode); setWFaults(st.wokwi.faults); setWDevice(st.wokwi.device_id) } }, [st.wokwi.running])

  const run = async (key: string, fn: () => Promise<any>) => { setBusy(key); setErr(null); try { const r = await fn(); /* refresh */ await refresh(); return r } catch (e: any) { setErr(e?.message || 'Action failed'); } finally { setBusy(null) } }

  const toggleWFault = (f: string) => setWFaults((prev) => prev.includes(f) ? prev.filter(x => x !== f) : [...prev, f])

  return (
    <Card className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="eyebrow flex items-center gap-2"><Radio size={14} className="text-cyan-300" />Piloter OBD / Wokwi (flux live vers le backend)</p>
        <button onClick={() => void refresh()} className="text-steel-400 hover:text-white" aria-label="Refresh"><RefreshCw size={14} /></button>
      </div>
      <p className="text-[11px] text-steel-400">Démarre un flux simulé <b className="text-steel-200">in-process</b> (sans script externe) qui alimente le buffer devices existant. Visible ensuite dans <b className="text-steel-200">Diagnostic → Live device</b>. Les simulateurs externes Wokwi/ELM327 restent supportés.</p>
      {err && <p className="text-xs text-crit">{err}</p>}

      <div className="grid gap-4 lg:grid-cols-2">
        {/* OBD */}
        <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-sm font-semibold text-white">OBD Emulator (ELM327)</div>
            <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${st.obd.running ? 'bg-ok/15 text-ok' : 'bg-white/5 text-steel-400'}`}>{st.obd.running ? <Wifi size={11}/> : <WifiOff size={11}/>}{st.obd.running ? 'RUNNING' : 'STOPPED'}</span>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="block"><span className="eyebrow mb-1 block">Scenario</span>
              <select className="field" value={obdScenario} onChange={(e) => setObdScenario(e.target.value)}>
                {st.obd_scenarios.map(s => <option key={s} value={s}>{s}</option>)}
              </select></label>
            <label className="block"><span className="eyebrow mb-1 block">Mode</span>
              <select className="field" value={obdMode} onChange={(e) => setObdMode(e.target.value)}>
                {st.obd_modes.map(s => <option key={s} value={s}>{s}</option>)}
              </select></label>
          </div>
          <div className="flex items-center gap-3 text-[11px]">
            <label className="flex items-center gap-2 text-steel-200"><input type="checkbox" checked={obdDiesel} onChange={(e)=>setObdDiesel(e.target.checked)} /> Diesel</label>
            <label className="flex items-center gap-2 text-steel-300">Device ID
              <input className="field !h-8 !py-0 w-36" value={obdDevice} onChange={(e)=>setObdDevice(e.target.value)} />
            </label>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button className="!h-9 !px-3" disabled={busy!==null} onClick={() => void run('obd-start', () => api.obdSimStart({ scenario: obdScenario, mode: obdMode, diesel: obdDiesel, device_id: obdDevice, extra_dtc: [] }))}>{st.obd.running ? 'Apply / Restart' : 'Start OBD'}</Button>
            <Button variant="ghost" className="!h-9 !px-3" disabled={busy!==null || !st.obd.running} onClick={() => void run('obd-upd', () => api.obdSimUpdate({ scenario: obdScenario, mode: obdMode, diesel: obdDiesel }))}>Update</Button>
            <Button variant="ghost" className="!h-9 !px-3" disabled={busy!==null || !st.obd.running} onClick={() => void run('obd-stop', () => api.obdSimStop())}>Stop</Button>
          </div>
          <div className="text-[10px] text-steel-400">samples: <span className="text-steel-200">{st.obd.samples_sent}</span> · dtc: <span className="text-steel-200">{st.obd.stored_dtc.join(', ') || 'none'}</span> {st.obd.last_error && <span className="text-crit">· {st.obd.last_error}</span>}</div>
        </div>

        {/* Wokwi */}
        <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-sm font-semibold text-white">Wokwi Virtual ECU</div>
            <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${st.wokwi.running ? 'bg-ok/15 text-ok' : 'bg-white/5 text-steel-400'}`}>{st.wokwi.running ? <Wifi size={11}/> : <WifiOff size={11}/>}{st.wokwi.running ? 'RUNNING' : 'STOPPED'}</span>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="block"><span className="eyebrow mb-1 block">Mode</span>
              <select className="field" value={wMode} onChange={(e) => setWMode(e.target.value)}>
                {st.wokwi_modes.map(s => <option key={s} value={s}>{s}</option>)}
              </select></label>
            <label className="block"><span className="eyebrow mb-1 block">Device ID</span>
              <input className="field" value={wDevice} onChange={(e)=>setWDevice(e.target.value)} /></label>
          </div>
          <div>
            <span className="eyebrow mb-1 block">Faults</span>
            <div className="flex flex-wrap gap-1.5">
              {st.wokwi_faults.map(f => {
                const on = wFaults.includes(f)
                return <button key={f} onClick={() => toggleWFault(f)} className={`rounded-full border px-2 py-1 text-[10px] font-semibold ${on ? 'border-orange-400/60 bg-orange-500/15 text-orange-100' : 'border-white/10 text-steel-400 hover:text-white'}`}>{f}</button>
              })}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button className="!h-9 !px-3" disabled={busy!==null} onClick={() => void run('w-start', () => api.wokwiSimStart({ mode: wMode, faults: wFaults, device_id: wDevice }))}>{st.wokwi.running ? 'Apply / Restart' : 'Start Wokwi'}</Button>
            <Button variant="ghost" className="!h-9 !px-3" disabled={busy!==null || !st.wokwi.running} onClick={() => void run('w-upd', () => api.wokwiSimUpdate({ mode: wMode, faults: wFaults }))}>Update</Button>
            <Button variant="ghost" className="!h-9 !px-3" disabled={busy!==null || !st.wokwi.running} onClick={() => void run('w-clr', () => api.wokwiSimUpdate({ clear_dtc: true }))}>Clear DTC</Button>
            <Button variant="ghost" className="!h-9 !px-3" disabled={busy!==null || !st.wokwi.running} onClick={() => void run('w-stop', () => api.wokwiSimStop())}>Stop</Button>
          </div>
          <div className="text-[10px] text-steel-400">samples: <span className="text-steel-200">{st.wokwi.samples_sent}</span> · stored: <span className="text-steel-200">{st.wokwi.stored_dtc.join(', ') || 'none'}</span> · pending: <span className="text-steel-200">{st.wokwi.pending_dtc.join(', ') || 'none'}</span> · mil: <span className="text-steel-200">{st.wokwi.mil ? 'on' : 'off'}</span> {st.wokwi.last_error && <span className="text-crit">· {st.wokwi.last_error}</span>}</div>
        </div>
      </div>
    </Card>
  )
}
