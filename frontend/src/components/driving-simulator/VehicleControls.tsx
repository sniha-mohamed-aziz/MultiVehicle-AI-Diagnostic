import { Pause, Play, RotateCcw, Square, Camera } from 'lucide-react'
import { Card, Button } from '@/components/ui'
import type { SimSnapshot } from './simulator.types'

function Slider({ label, value, onChange, min=0, max=100, unit='%', color='bg-cyan-400' }: { label: string; value: number; onChange: (v:number)=>void; min?: number; max?: number; unit?: string; color?: string }) {
  return (
    <label className="block">
      <div className="mb-1.5 flex items-center justify-between text-[11px]">
        <span className="text-steel-300">{label}</span>
        <span className="readout text-white">{Math.round(value)}{unit}</span>
      </div>
      <input type="range" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-cyan-400" />
      <div className="mt-1 h-1 overflow-hidden rounded-full bg-white/10"><div className={`h-full ${color}`} style={{ width: `${((value-min)/(max-min))*100}%` }} /></div>
    </label>
  )
}

export function VehicleControls({ snap, onThrottle, onBrake, onStart, onStop, onPause, onReset, cameraMode, onToggleCamera }:
  { snap: SimSnapshot; onThrottle:(v:number)=>void; onBrake:(v:number)=>void; onStart:()=>void; onStop:()=>void; onPause:()=>void; onReset:()=>void; cameraMode: 'chase'|'cockpit'; onToggleCamera: ()=>void }) {
  const running = snap.phase === 'running'
  const stopped = snap.phase === 'stopped'
  return (
    <Card className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="eyebrow">Vehicle controls</p>
        <span className={`rounded-full px-2.5 py-1 text-[10px] font-bold tracking-widest ${running ? 'bg-ok/15 text-ok border border-ok/30' : snap.phase==='paused' ? 'bg-warn/15 text-warn border border-warn/30' : 'bg-white/5 text-steel-300 border border-white/10'}`}>{snap.phase.toUpperCase()}</span>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <Button onClick={onStart} disabled={running} className="!h-10 !px-3"><Play size={14}/>START</Button>
        <Button variant="ghost" onClick={onStop} disabled={stopped} className="!h-10 !px-3"><Square size={14}/>STOP</Button>
        <Button variant="ghost" onClick={onPause} disabled={stopped} className="!h-10 !px-3"><Pause size={14}/>{snap.phase==='paused'?'RESUME':'PAUSE'}</Button>
        <Button variant="ghost" onClick={onReset} className="!h-10 !px-3"><RotateCcw size={14}/>RESET</Button>
      </div>
      <Button variant="ghost" onClick={onToggleCamera} className="w-full !h-9"><Camera size={14}/>Camera: {cameraMode === 'chase' ? 'Third person' : 'Cockpit'}</Button>

      <div className="space-y-4 pt-1">
        <Slider label="Accélérateur" value={snap.controls.throttle} onChange={onThrottle} color="bg-cyan-400" />
        <Slider label="Frein" value={snap.controls.brake} onChange={onBrake} color="bg-orange-400" />
      </div>

      <div className="hairline" />
      <p className="eyebrow">Live parameters</p>
      <div className="grid grid-cols-2 gap-2 text-[11px]">
        {[
          ['Vitesse', `${snap.telemetry.speedKmh.toFixed(0)} km/h`],
          ['RPM', `${Math.round(snap.telemetry.rpm)}`],
          ['Temp moteur', `${snap.telemetry.coolantTempC.toFixed(1)} °C`],
          ['Charge', `${snap.telemetry.engineLoadPct.toFixed(1)} %`],
          ['Papillon', `${snap.telemetry.throttlePct.toFixed(1)} %`],
          ['Distance', `${(snap.distanceM/1000).toFixed(2)} km`],
        ].map(([k,v]) => (
          <div key={k} className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-2.5 py-2">
            <div className="text-steel-400">{k}</div>
            <div className="readout mt-0.5 text-sm text-white">{v}</div>
          </div>
        ))}
      </div>
      <p className="text-[10px] text-steel-400">Les valeurs évoluent en temps réel. La température/capteurs réagissent aux pannes injectées.</p>
    </Card>
  )
}

