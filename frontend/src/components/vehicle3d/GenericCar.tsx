import { useEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useFrame, useThree, type ThreeEvent } from '@react-three/fiber'
import type { ComponentId, ComponentStatus } from '@/types/api'
import { applyStatus } from './statusFx'
import type { Tier } from '@/hooks/common'

/** Procedural GENERIC reference sedan. It is NOT any specific make or model and is always labelled as such by the UI. */

function smoothShape(pts: [number, number][]): THREE.Shape {
  const curve = new THREE.CatmullRomCurve3(pts.map(([x, y]) => new THREE.Vector3(x, y, 0)), true, 'centripetal')
  return new THREE.Shape(curve.getPoints(160).map((p) => new THREE.Vector2(p.x, p.y)))
}

function extrude(shape: THREE.Shape, depth: number, bevel: number) {
  const g = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 6, curveSegments: 1 })
  g.translate(0, 0, -depth / 2)
  g.computeVertexNormals()
  return g
}

export interface CarProps {
  statuses: Partial<Record<ComponentId, ComponentStatus>>
  reveal: boolean
  hovered: ComponentId | null
  selected: ComponentId | null
  xray: number
  tier: Tier
  animate: boolean
  onHover: (id: ComponentId | null) => void
  onSelect: (id: ComponentId) => void
}

export function GenericCar(p: CarProps) {
  const tub = useMemo(() => extrude(smoothShape([
    [-2.24, 0.34], [-2.28, 0.62], [-2.1, 0.86], [-1.4, 0.9], [0.6, 0.92], [1.45, 0.86], [2.12, 0.74], [2.26, 0.56], [2.2, 0.36], [1.0, 0.3], [-1.0, 0.3],
  ]), 1.3, 0.14), [])
  const cabin = useMemo(() => extrude(smoothShape([
    [-1.55, 0.96], [-1.1, 1.3], [-0.55, 1.43], [0.1, 1.42], [0.5, 1.28], [0.82, 1.0], [-0.3, 0.94],
  ]), 1.22, 0.05), [])
  useEffect(() => () => { tub.dispose(); cabin.dispose() }, [tub, cabin])

  const bodyMat = useMemo(() => {
    const m = p.tier === 'low'
      ? new THREE.MeshStandardMaterial({ color: '#5a6477', metalness: 0.8, roughness: 0.32, envMapIntensity: 1.8 })
      : new THREE.MeshPhysicalMaterial({ color: '#566074', metalness: 0.85, roughness: 0.26, clearcoat: 1, clearcoatRoughness: 0.06, envMapIntensity: 2.4 })
    m.transparent = true
    return m
  }, [p.tier])
  const glassMat = useMemo(() => {
    const m = new THREE.MeshStandardMaterial({ color: '#10151d', metalness: 0.95, roughness: 0.06, envMapIntensity: 2.6 })
    m.transparent = true
    return m
  }, [])
  const invalidate = useThree((s) => s.invalidate)

  useFrame((_, dt) => {
    const target = p.xray
    const cur = bodyMat.opacity
    if (Math.abs(cur - target) > 0.002) {
      const next = THREE.MathUtils.damp(cur, target, 7, dt)
      bodyMat.opacity = next
      glassMat.opacity = Math.min(1, next + 0.05)
      bodyMat.depthWrite = glassMat.depthWrite = next > 0.96
      invalidate()
    }
  })

  const tireMat = useMemo(() => new THREE.MeshStandardMaterial({ color: '#0b0c0e', roughness: 0.85, metalness: 0.1 }), [])
  const rimMat = useMemo(() => new THREE.MeshStandardMaterial({ color: '#aeb6c4', metalness: 1, roughness: 0.22 }), [])
  const headMat = useMemo(() => new THREE.MeshBasicMaterial({ color: '#cfe6ff' }), [])
  const tailMat = useMemo(() => new THREE.MeshBasicMaterial({ color: '#ff2a3a' }), [])

  const wheels: [number, number][] = [[1.4, 0.8], [1.4, -0.8], [-1.38, 0.8], [-1.38, -0.8]]

  return (
    <group>
      <mesh geometry={tub} material={bodyMat} />
      <mesh geometry={cabin} material={glassMat} />
      {wheels.map(([x, z], i) => (
        <group key={i} position={[x, 0.36, z]} rotation={[Math.PI / 2, 0, 0]}>
          <mesh material={tireMat}><cylinderGeometry args={[0.36, 0.36, 0.26, 36]} /></mesh>
          <mesh material={rimMat}><cylinderGeometry args={[0.23, 0.23, 0.28, 24]} /></mesh>
          <mesh material={tireMat}><cylinderGeometry args={[0.08, 0.08, 0.3, 12]} /></mesh>
        </group>
      ))}
      {[0.5, -0.5].map((z) => (
        <mesh key={'h' + z} material={headMat} position={[2.3, 0.64, z]}><boxGeometry args={[0.05, 0.07, 0.3]} /></mesh>
      ))}
      {[0.55, -0.55].map((z) => (
        <mesh key={'t' + z} material={tailMat} position={[-2.33, 0.7, z]}><boxGeometry args={[0.05, 0.07, 0.34]} /></mesh>
      ))}
      <Mechanicals {...p} />
    </group>
  )
}

/* ───────── mechanical components, each with ONE shared emissive material ───────── */

function useCompMaterial() {
  return useMemo(() => new THREE.MeshStandardMaterial({ color: '#39414d', metalness: 0.85, roughness: 0.4, emissive: new THREE.Color('#3b6fb8'), emissiveIntensity: 0.05 }), [])
}

function Comp({ id, children, p, mat }: { id: ComponentId; children: React.ReactNode; p: CarProps; mat: THREE.MeshStandardMaterial }) {
  const invalidate = useThree((s) => s.invalidate)
  const ref = useRef(0)
  useFrame((s) => {
    applyStatus(mat, p.statuses[id], p.reveal, p.hovered === id, p.selected === id, s.clock.elapsedTime, p.animate)
    const pulsing = p.animate && p.reveal && (p.statuses[id] === 'critical' || p.statuses[id] === 'warning')
    if (pulsing) invalidate()
    ref.current++
  })
  useEffect(() => { invalidate() }, [p.statuses, p.reveal, p.hovered, p.selected, invalidate])
  const over = (e: ThreeEvent<PointerEvent>) => { e.stopPropagation(); p.onHover(id); document.body.style.cursor = 'pointer' }
  const out = () => { p.onHover(null); document.body.style.cursor = '' }
  const click = (e: ThreeEvent<MouseEvent>) => { e.stopPropagation(); p.onSelect(id) }
  return <group onPointerOver={over} onPointerOut={out} onClick={click}>{children}</group>
}

function Mechanicals(p: CarProps) {
  const engine = useCompMaterial(), cooling = useCompMaterial(), intake = useCompMaterial()
  const fuel = useCompMaterial(), exhaust = useCompMaterial(), ecu = useCompMaterial()
  return (
    <>
      <Comp id="engine" p={p} mat={engine}>
        <mesh material={engine} position={[1.45, 0.58, 0]}><boxGeometry args={[0.78, 0.42, 0.58]} /></mesh>
        {[-0.27, -0.09, 0.09, 0.27].map((x) => (
          <mesh key={x} material={engine} position={[1.45 + x, 0.84, 0]}><boxGeometry args={[0.13, 0.1, 0.5]} /></mesh>
        ))}
        <mesh material={engine} position={[1.45, 0.42, 0]}><boxGeometry args={[0.7, 0.14, 0.5]} /></mesh>
      </Comp>
      <Comp id="cooling" p={p} mat={cooling}>
        <mesh material={cooling} position={[2.12, 0.6, 0]}><boxGeometry args={[0.07, 0.42, 0.9]} /></mesh>
        <mesh material={cooling} position={[1.97, 0.6, 0]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.2, 0.2, 0.05, 28]} /></mesh>
        <mesh material={cooling} position={[1.88, 0.76, 0.3]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.03, 0.03, 0.4, 10]} /></mesh>
      </Comp>
      <Comp id="intake" p={p} mat={intake}>
        <mesh material={intake} position={[1.28, 0.93, 0.42]}><boxGeometry args={[0.46, 0.15, 0.28]} /></mesh>
        <mesh material={intake} position={[1.2, 0.9, 0.2]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.06, 0.06, 0.34, 14]} /></mesh>
      </Comp>
      <Comp id="fuel" p={p} mat={fuel}>
        <mesh material={fuel} position={[1.62, 0.95, -0.34]} rotation={[Math.PI / 2, 0, 0]}><cylinderGeometry args={[0.04, 0.04, 0.5, 12]} /></mesh>
        <mesh material={fuel} position={[-1.45, 0.46, 0]}><boxGeometry args={[0.95, 0.2, 0.8]} /></mesh>
      </Comp>
      <Comp id="exhaust" p={p} mat={exhaust}>
        <mesh material={exhaust} position={[-0.9, 0.34, 0.28]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.045, 0.045, 2.6, 12]} /></mesh>
        <mesh material={exhaust} position={[0.45, 0.36, 0.28]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.1, 0.1, 0.42, 16]} /></mesh>
        <mesh material={exhaust} position={[-1.95, 0.38, 0.28]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.1, 0.1, 0.55, 16]} /></mesh>
      </Comp>
      <Comp id="ecu" p={p} mat={ecu}>
        <mesh material={ecu} position={[1.1, 0.8, -0.55]}><boxGeometry args={[0.22, 0.07, 0.17]} /></mesh>
      </Comp>
    </>
  )
}
