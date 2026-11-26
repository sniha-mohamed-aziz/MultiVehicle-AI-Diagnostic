import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { ContactShadows, Environment, Lightformer, MeshReflectorMaterial, OrbitControls, PerformanceMonitor } from '@react-three/drei'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'
import type { ComponentId, ComponentStatus, SensorKey, VisualAsset } from '@/types/api'
import type { Phase } from '@/hooks/useDiagnosticRun'
import type { Tier } from '@/hooks/common'
import { COLORS } from '@/lib/domain'
import { BG, GENERIC_ANCHORS, GENERIC_BOUNDS, PRESETS, SENSOR_ANCHORS, SENSOR_COMPONENT, type CamGoal, type PresetName, type V3 } from './constants'
import { GenericCar } from './GenericCar'
import { GlbCar } from './GlbCar'
import { ScanFx } from './ScanFx'
import { statusColor } from './statusFx'

export interface StageProps {
  visual: VisualAsset
  statuses: Partial<Record<ComponentId, ComponentStatus>>
  reveal: boolean
  recorded: SensorKey[]
  phase: Phase
  progress: number
  acquired: number
  selected: ComponentId | null
  onSelect: (id: ComponentId | null) => void
  preset: PresetName
  presetNonce: number
  tier: Tier
  reduced: boolean
  autoRotate: boolean
  xray: number
  onDecline: () => void
  onFail: () => void
}

function CameraRig({ goal, nonce, reduced, controls }: { goal: CamGoal; nonce: number; reduced: boolean; controls: React.RefObject<OrbitControlsImpl | null> }) {
  const { camera, invalidate } = useThree()
  const active = useRef<CamGoal | null>(null)
  const tmp = useMemo(() => new THREE.Vector3(), [])
  useEffect(() => {
    const c = controls.current
    if (!c) return
    if (reduced) {
      camera.position.set(...goal.pos); c.target.set(...goal.target); c.update(); invalidate()
    } else { active.current = goal; invalidate() }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [goal, nonce, reduced])
  useEffect(() => {
    const c = controls.current
    if (!c) return
    const stop = () => { active.current = null }
    c.addEventListener('start', stop)
    return () => c.removeEventListener('start', stop)
  }, [controls])
  useFrame((_, dt) => {
    const g = active.current, c = controls.current
    if (!g || !c) return
    const d = Math.min(dt, 0.05)
    camera.position.set(
      THREE.MathUtils.damp(camera.position.x, g.pos[0], 3.4, d),
      THREE.MathUtils.damp(camera.position.y, g.pos[1], 3.4, d),
      THREE.MathUtils.damp(camera.position.z, g.pos[2], 3.4, d))
    c.target.set(
      THREE.MathUtils.damp(c.target.x, g.target[0], 3.4, d),
      THREE.MathUtils.damp(c.target.y, g.target[1], 3.4, d),
      THREE.MathUtils.damp(c.target.z, g.target[2], 3.4, d))
    c.update()
    const dist = camera.position.distanceTo(tmp.set(...g.pos)) + c.target.distanceTo(tmp.set(...g.target))
    if (dist < 0.01) active.current = null
    invalidate()
  })
  return null
}

/** Sensor/component points. Sensor points only appear once the scan has passed AND the backend delivered data. */
function Points({ p, anchors, sweepX }: { p: StageProps; anchors: Partial<Record<ComponentId, V3>>; sweepX: React.RefObject<number> }) {
  const group = useRef<THREE.Group>(null)
  const invalidate = useThree((s) => s.invalidate)
  const sensors = p.visual.mode === 'generic' ? p.recorded : []
  useFrame((s) => {
    if (!group.current) return
    const t = s.clock.elapsedTime
    group.current.children.forEach((child) => {
      const d = child.userData as { kind: 'sensor' | 'comp'; x: number; status?: ComponentStatus }
      let vis = true
      let scale = 1
      if (d.kind === 'sensor') {
        const scanning = p.phase === 'acquiring' || p.phase === 'analyzing'
        vis = p.phase === 'complete' || (scanning && p.acquired > 0 && sweepX.current >= d.x)
        scale = 0.7
      } else {
        scale = p.selected && child.name === p.selected ? 1.5 : 1
      }
      child.visible = vis
      if (vis && p.reveal && (d.status === 'critical' || d.status === 'warning') && p.reduced === false) scale *= 1 + 0.22 * Math.sin(t * 4)
      child.scale.setScalar(scale)
    })
    if (p.phase === 'acquiring' || p.phase === 'analyzing' || (p.reveal && !p.reduced)) invalidate()
  })
  return (
    <group ref={group}>
      {(Object.keys(anchors) as ComponentId[]).map((id) => {
        const a = anchors[id]!
        const st = p.statuses[id]
        const col = statusColor(st, p.reveal)
        return (
          <mesh key={id} name={id} position={a} userData={{ kind: 'comp', x: a[0], status: st }} renderOrder={12} onClick={(e) => { e.stopPropagation(); p.onSelect(id) }}>
            <sphereGeometry args={[0.07, 20, 20]} />
            <meshBasicMaterial color={col} transparent opacity={0.95} depthTest={false} toneMapped={false} />
          </mesh>
        )
      })}
      {sensors.map((k) => {
        const a = SENSOR_ANCHORS[k]
        const comp = SENSOR_COMPONENT[k]
        const st = p.statuses[comp]
        return (
          <mesh key={k} position={a} userData={{ kind: 'sensor', x: a[0], status: st }} renderOrder={11}>
            <sphereGeometry args={[0.04, 12, 12]} />
            <meshBasicMaterial color={p.reveal ? statusColor(st, true) : new THREE.Color(COLORS.blueGlow)} transparent opacity={0.9} depthTest={false} toneMapped={false} />
          </mesh>
        )
      })}
    </group>
  )
}

function Studio({ tier }: { tier: Tier }) {
  return (
    <>
      <color attach="background" args={[BG]} />
      <fog attach="fog" args={[BG, 11, 26]} />
      <ambientLight intensity={0.45} />
      <directionalLight position={[-4, 6, 3]} intensity={2.2} color="#dfe8ff" />
      <directionalLight position={[5, 3, 4]} intensity={0.9} color="#ffffff" />
      <spotLight position={[6, 4, -5]} angle={0.5} penumbra={1} intensity={60} color={COLORS.blue} />
      <Environment resolution={256} frames={1}>
        <Lightformer form="rect" intensity={3.2} position={[0, 5.5, 0]} rotation-x={Math.PI / 2} scale={[11, 3, 1]} color="#ffffff" />
        <Lightformer form="rect" intensity={2.2} position={[-6, 1.4, 0]} rotation-y={Math.PI / 2} scale={[9, 1.6, 1]} color="#dbe6ff" />
        <Lightformer form="rect" intensity={1.6} position={[6, 1.2, 3]} rotation-y={-Math.PI / 2} scale={[7, 1.2, 1]} color="#ffffff" />
        <Lightformer form="rect" intensity={2.4} position={[2, 1.6, -6]} scale={[10, 0.9, 1]} color={COLORS.blue} />
        <Lightformer form="ring" intensity={1.2} position={[0, 3, 6]} scale={3} color="#ffd9b0" />
      </Environment>
      {tier === 'high' ? (
        <mesh rotation-x={-Math.PI / 2} position={[0, 0, 0]}>
          <circleGeometry args={[10, 72]} />
          <MeshReflectorMaterial blur={[260, 90]} resolution={512} mixBlur={1} mixStrength={34} roughness={1} depthScale={1.1} minDepthThreshold={0.4}
            maxDepthThreshold={1.4} color="#12141a" metalness={0.55} mirror={0} />
        </mesh>
      ) : (
        <mesh rotation-x={-Math.PI / 2}><circleGeometry args={[10, 48]} /><meshStandardMaterial color="#12141a" roughness={0.85} metalness={0.3} /></mesh>
      )}
      {tier !== 'low' && <ContactShadows position={[0, 0.005, 0]} opacity={0.75} scale={9} blur={2.4} far={2.2} frames={1} resolution={512} />}
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.006, 0]}>
        <ringGeometry args={[3.35, 3.38, 96]} /><meshBasicMaterial color={COLORS.blue} transparent opacity={0.35} />
      </mesh>
    </>
  )
}

function Scene(p: StageProps) {
  const controls = useRef<OrbitControlsImpl>(null)
  const [hovered, setHovered] = useState<ComponentId | null>(null)
  const [glbAnchors, setGlbAnchors] = useState<Partial<Record<ComponentId, V3>>>({})
  const [bounds, setBounds] = useState(GENERIC_BOUNDS)
  const [interacting, setInteracting] = useState(false)
  const resume = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const sweepX = useRef(-99)
  const invalidate = useThree((s) => s.invalidate)
  const animate = !p.reduced

  const anchors = p.visual.mode === 'exact' ? glbAnchors : GENERIC_ANCHORS
  const goal: CamGoal = useMemo(() => {
    if (p.selected && anchors[p.selected]) {
      const a = anchors[p.selected]!
      return { pos: [a[0] + 2.6, a[1] + 1.5, a[2] + 3.0], target: a }
    }
    return PRESETS[p.preset]
  }, [p.preset, p.selected, anchors])

  const onAnchors = useCallback((a: Partial<Record<ComponentId, V3>>, minX: number, maxX: number) => {
    setGlbAnchors(a); setBounds({ minX, maxX })
  }, [])
  useEffect(() => () => { clearTimeout(resume.current); document.body.style.cursor = '' }, [])

  const car = { statuses: p.statuses, reveal: p.reveal, hovered, selected: p.selected, xray: p.xray, tier: p.tier, animate, onHover: setHovered, onSelect: (id: ComponentId) => p.onSelect(id) }
  const scanning = p.phase === 'acquiring' || p.phase === 'analyzing'

  return (
    <>
      <Studio tier={p.tier} />
      <Suspense fallback={null}>
        {p.visual.mode === 'exact' && p.visual.url
          ? <GlbCar {...car} visual={p.visual} onAnchors={onAnchors} />
          : <GenericCar {...car} />}
      </Suspense>
      <ScanFx phase={p.phase} progress={p.progress} minX={bounds.minX} maxX={bounds.maxX} animate={animate} onSweep={(x) => { sweepX.current = x }} />
      <Points p={p} anchors={anchors} sweepX={sweepX} />
      <OrbitControls ref={controls} makeDefault enablePan={false} enableDamping dampingFactor={0.08} minDistance={3.2} maxDistance={13} zoomSpeed={0.7}
        rotateSpeed={0.6} maxPolarAngle={Math.PI * 0.52} autoRotate={p.autoRotate && animate && !interacting && !scanning && !p.selected} autoRotateSpeed={0.55}
        onStart={() => { clearTimeout(resume.current); setInteracting(true) }}
        onEnd={() => { clearTimeout(resume.current); resume.current = setTimeout(() => { setInteracting(false); invalidate() }, 3500) }} />
      <CameraRig goal={goal} nonce={p.presetNonce} reduced={p.reduced} controls={controls} />
      <PerformanceMonitor flipflops={2} onDecline={p.onDecline} />
    </>
  )
}

export default function Stage(p: StageProps) {
  const dpr: [number, number] = p.tier === 'low' ? [1, 1] : p.tier === 'medium' ? [1, 1.5] : [1, 2]
  return (
    <Canvas
      frameloop={p.reduced ? 'demand' : 'always'}
      dpr={dpr}
      camera={{ position: PRESETS.iso.pos, fov: 36, near: 0.1, far: 80 }}
      gl={{ antialias: p.tier !== 'low', powerPreference: 'high-performance', alpha: false }}
      onPointerMissed={() => p.onSelect(null)}
      onCreated={({ gl }) => {
        gl.toneMapping = THREE.ACESFilmicToneMapping
        gl.toneMappingExposure = 1.05
        gl.domElement.addEventListener('webglcontextlost', (e) => { e.preventDefault(); p.onFail() })
      }}
    >
      <Scene {...p} />
    </Canvas>
  )
}
