import { useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'

function Wheel({ position, radius = 0.38, width = 0.28 }: { position: [number, number, number]; radius?: number; width?: number }) {
  const ref = useRef<THREE.Group>(null!)
  return (
    <group ref={ref} position={position}>
      {/* tire */}
      <mesh rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[radius, radius, width, 20]} />
        <meshStandardMaterial color="#1a1d22" roughness={0.9} metalness={0.2} />
      </mesh>
      {/* rim */}
      <mesh rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[radius * 0.62, radius * 0.62, width + 0.02, 16]} />
        <meshStandardMaterial color="#9aa3ad" roughness={0.25} metalness={0.8} />
      </mesh>
      {/* spokes */}
      {[0, 60, 120].map((a) => (
        <mesh key={a} rotation={[0, 0, Math.PI / 2]} position={[0, 0, 0]}>
          <boxGeometry args={[radius * 1.05, 0.07, width + 0.03]} />
          <meshStandardMaterial color="#7f8a96" metalness={0.7} roughness={0.3} />
        </mesh>
      ))}
    </group>
  )
}

export function VehicleModel({ speedKmh, braking, throttle, status }: { speedKmh: number; braking: boolean; throttle: number; status: 'NORMAL' | 'WARNING' | 'CRITICAL' }) {
  const group = useRef<THREE.Group>(null!)
  const wheelFL = useRef<THREE.Group>(null!)
  const wheelFR = useRef<THREE.Group>(null!)
  const wheelRL = useRef<THREE.Group>(null!)
  const wheelRR = useRef<THREE.Group>(null!)
  const glow = useRef<THREE.MeshBasicMaterial>(null!)

  useFrame((_, dt) => {
    const rot = (speedKmh / 3.6) * dt * 1.4
    ;[wheelFL, wheelFR, wheelRL, wheelRR].forEach((w) => { if (w.current) w.current.rotation.x -= rot })
    // subtle body vibration when misfire/critical or high rpm feel
    if (group.current) {
      const vib = status === 'CRITICAL' ? Math.sin(Date.now() * 0.05) * 0.012 : status === 'WARNING' ? Math.sin(Date.now() * 0.03) * 0.004 : 0
      group.current.position.y = 0.42 + vib
      group.current.rotation.z = vib * 0.4
    }
    if (glow.current) {
      const base = status === 'CRITICAL' ? 0.9 : status === 'WARNING' ? 0.5 : 0.15
      glow.current.opacity = base + (throttle > 50 ? 0.15 : 0)
    }
  })

  const bodyColor = status === 'CRITICAL' ? '#6b1f1f' : status === 'WARNING' ? '#5a3a12' : '#1f5ea8'
  const accent = status === 'CRITICAL' ? '#ff5a5a' : status === 'WARNING' ? '#ffb347' : '#58d5ff'

  return (
    <group ref={group} position={[0, 0.42, 0]}>
      {/* lower body */}
      <mesh castShadow receiveShadow position={[0, 0.28, 0]}>
        <boxGeometry args={[1.9, 0.42, 4.2]} />
        <meshStandardMaterial color={bodyColor} metalness={0.55} roughness={0.35} />
      </mesh>
      {/* cabin */}
      <mesh castShadow position={[0, 0.72, -0.25]}>
        <boxGeometry args={[1.55, 0.55, 1.8]} />
        <meshStandardMaterial color={bodyColor} metalness={0.45} roughness={0.4} />
      </mesh>
      {/* windshield */}
      <mesh position={[0, 0.75, 0.7]} rotation={[-0.55, 0, 0]}>
        <boxGeometry args={[1.45, 0.52, 0.06]} />
        <meshStandardMaterial color="#8fd3ff" transparent opacity={0.35} metalness={0.1} roughness={0.05} />
      </mesh>
      {/* rear window */}
      <mesh position={[0, 0.76, -1.2]} rotation={[0.55, 0, 0]}>
        <boxGeometry args={[1.4, 0.45, 0.06]} />
        <meshStandardMaterial color="#8fd3ff" transparent opacity={0.28} metalness={0.1} roughness={0.05} />
      </mesh>
      {/* headlights */}
      {[-0.55, 0.55].map((x) => (
        <mesh key={`h${x}`} position={[x, 0.28, 2.12]}>
          <boxGeometry args={[0.45, 0.16, 0.05]} />
          <meshStandardMaterial color="#fff6c7" emissive="#fff2a8" emissiveIntensity={1.2} />
        </mesh>
      ))}
      {/* tail lights */}
      {[-0.6, 0.6].map((x) => (
        <mesh key={`t${x}`} position={[x, 0.32, -2.12]}>
          <boxGeometry args={[0.5, 0.14, 0.05]} />
          <meshStandardMaterial color="#ff4d4d" emissive="#ff2a2a" emissiveIntensity={braking ? 2.2 : 0.7} />
        </mesh>
      ))}
      {/* underglow / status strip */}
      <mesh position={[0, 0.05, 0]}>
        <boxGeometry args={[1.7, 0.03, 3.8]} />
        <meshBasicMaterial ref={glow} color={accent} transparent opacity={0.2} />
      </mesh>
      {/* bumpers */}
      <mesh position={[0, 0.12, 2.05]} castShadow>
        <boxGeometry args={[1.95, 0.2, 0.25]} />
        <meshStandardMaterial color="#2a2f36" metalness={0.4} roughness={0.5} />
      </mesh>
      <mesh position={[0, 0.12, -2.05]} castShadow>
        <boxGeometry args={[1.95, 0.2, 0.25]} />
        <meshStandardMaterial color="#2a2f36" metalness={0.4} roughness={0.5} />
      </mesh>

      {/* wheels (groups so we can rotate around X) */}
      <group ref={wheelFL}><Wheel position={[-0.9, -0.05, 1.35]} /></group>
      <group ref={wheelFR}><Wheel position={[0.9, -0.05, 1.35]} /></group>
      <group ref={wheelRL}><Wheel position={[-0.9, -0.05, -1.35]} /></group>
      <group ref={wheelRR}><Wheel position={[0.9, -0.05, -1.35]} /></group>
    </group>
  )
}
