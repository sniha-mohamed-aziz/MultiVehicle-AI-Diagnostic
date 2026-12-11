import { useMemo, useState } from 'react'
import { Car } from 'lucide-react'
import { PageHeader, SourceBadge, DemoBadge } from '@/components/ui'
import { useAsync } from '@/hooks/common'
import { api } from '@/services/api'
import { useApp } from '@/store/app'
import { VehicleScene } from './VehicleScene'
import { VehicleControls } from './VehicleControls'
import { FaultInjectionPanel } from './FaultInjectionPanel'
import { TelemetryDashboard } from './TelemetryDashboard'
import { SensorCharts } from './SensorCharts'
import { SimulationEvents } from './SimulationEvents'
import { DiagnosisPanel } from './DiagnosisPanel'
import { SimulatorBridgePanel } from './SimulatorBridgePanel'
import { useDrivingSimulator } from './useDrivingSimulator'

export default function DrivingSimulator() {
  const sim = useDrivingSimulator()
  const [cameraMode, setCameraMode] = useState<'chase' | 'cockpit'>('chase')
  const { activeVehicleId } = useApp()
  const vehicles = useAsync(() => api.vehicles({ limit: 100 }), [])
  const list = vehicles.data?.items ?? []
  const [vehicleId, setVehicleId] = useState<number | ''>(activeVehicleId || '')
  const vehicle = useMemo(() => list.find((v) => v.id === vehicleId) ?? (list.length ? list[0] : null), [list, vehicleId])
  // keep selection in sync when list loads
  if (vehicle && vehicleId === '' && vehicle.id) {
    // set once via microtask-safe guard in render
    setTimeout(() => setVehicleId((v) => v || vehicle.id), 0)
  }

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="3D Driving Simulator"
        title="Centre de simulation automobile"
        subtitle="Simulez la conduite, injectez des pannes, observez les capteurs en temps réel, puis lancez le diagnostic IA AutoDiag Pro existant."
        actions={<><SourceBadge source="simulated" /><DemoBadge>SIMULATION ONLY</DemoBadge></>}
      />

      <div className="grid gap-5 2xl:grid-cols-[320px_minmax(0,1fr)_340px]">
        <div className="space-y-5 2xl:order-1">
          <VehicleControls
            snap={sim.snap}
            onThrottle={sim.throttle}
            onBrake={sim.brake}
            onStart={sim.start}
            onStop={sim.stop}
            onPause={sim.pause}
            onReset={sim.reset}
            cameraMode={cameraMode}
            onToggleCamera={() => setCameraMode((m) => m === 'chase' ? 'cockpit' : 'chase')}
          />
        </div>

        <div className="space-y-5 2xl:order-2">
          <div className="h-[420px] md:h-[560px]">
            <VehicleScene snap={sim.snap} cameraMode={cameraMode} />
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
              <p className="eyebrow">Mode</p>
              <p className="mt-1 text-sm font-semibold text-white flex items-center gap-2"><Car size={15} className="text-cyan-300" />{cameraMode === 'chase' ? 'Caméra 3e personne' : 'Caméra cockpit'}</p>
            </div>
            <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
              <p className="eyebrow">Moteur</p>
              <p className="mt-1 text-sm font-semibold text-white">{sim.snap.phase === 'running' ? 'En marche' : sim.snap.phase === 'paused' ? 'En pause' : 'Arrêté'}</p>
            </div>
            <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
              <p className="eyebrow">Pannes actives</p>
              <p className="mt-1 text-sm font-semibold text-white">{sim.snap.dtcs.length ? sim.snap.dtcs.join(', ') : 'Aucune'}</p>
            </div>
          </div>
        </div>

        <div className="space-y-5 2xl:order-3">
          <FaultInjectionPanel
            snap={sim.snap}
            onToggleFault={sim.toggleFault}
            onApplyScenario={sim.applyScenario}
            onClear={sim.clearAllFaults}
          />
        </div>
      </div>

      <SimulatorBridgePanel />

      <TelemetryDashboard snap={sim.snap} />
      <SensorCharts history={sim.history} />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <DiagnosisPanel
          snap={sim.snap}
          vehicle={vehicle}
          vehicles={list}
          onVehicleChange={(id) => setVehicleId(id)}
          onRun={() => void sim.runDiagnosis(vehicle)}
          loading={sim.diagLoading}
          error={sim.diagError}
          result={sim.diagResult}
        />
        <SimulationEvents events={sim.events} />
      </div>

      <p className="text-[11px] text-steel-500">
        Simulation pédagogique uniquement (données générées côté navigateur). Le diagnostic IA utilise l'endpoint backend existant d'AutoDiag Pro; les simulateurs Wokwi/ELM327 existants ne sont pas modifiés.
      </p>
    </div>
  )
}


