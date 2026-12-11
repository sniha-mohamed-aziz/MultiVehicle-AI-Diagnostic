import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'

export function RoadEnvironment({ speedKmh, running }: { speedKmh: number; running: boolean }) {
  const stripesRef = useRef<THREE.Group>(null!)
  const sideRef = useRef<THREE.Group>(null!)

  const stripeZs = useMemo(() => Array.from({ length: 18 }, (_, i) => -60 + i * 8), [])
  const treeZs = useMemo(() => Array.from({ length: 10 }, (_, i) => -70 + i * 16), [])

  useFrame((_, dt) => {
    const move = running ? (speedKmh / 3.6) * dt : 0
    if (stripesRef.current) {
      for (const child of stripesRef.current.children) {
        child.position.z += move
        if (child.position.z > 20) child.position.z -= 18 * 8
      }
    }
    if (sideRef.current) {
      for (const child of sideRef.current.children) {
        child.position.z += move
        if (child.position.z > 24) child.position.z -= 10 * 16
      }
    }
  })

  return (
    <group>
      {/* ground */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
        <planeGeometry args={[120, 200]} />
        <meshStandardMaterial color="#1a2a1a" roughness={1} />
      </mesh>
      {/* road */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, -10]} receiveShadow>
        <planeGeometry args={[10, 200]} />
        <meshStandardMaterial color="#2a2f35" roughness={0.95} metalness={0.05} />
      </mesh>
      {/* shoulders */}
      {[-5.2, 5.2].map((x) => (
        <mesh key={x} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.015, -10]}>
          <planeGeometry args={[0.25, 200]} />
          <meshStandardMaterial color="#d7dbe0" />
        </mesh>
      ))}
      {/* center stripes */}
      <group ref={stripesRef}>
        {stripeZs.map((z, i) => (
          <mesh key={i} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, z]}>
            <planeGeometry args={[0.28, 3.2]} />
            <meshStandardMaterial color="#f2c14e" emissive="#f2c14e" emissiveIntensity={0.15} />
          </mesh>
        ))}
      </group>
      {/* side posts / trees */}
      <group ref={sideRef}>
        {treeZs.flatMap((z, i) => ([-8, 8].map((x) => (
          <group key={`${i}-${x}`} position={[x, 0, z]}>
            <mesh position={[0, 0.9, 0]} castShadow>
              <cylinderGeometry args={[0.12, 0.16, 1.8, 8]} />
              <meshStandardMaterial color="#5b3d24" roughness={1} />
            </mesh>
            <mesh position={[0, 2.2, 0]} castShadow>
              <coneGeometry args={[1.1, 2.4, 8]} />
              <meshStandardMaterial color={i % 2 ? '#1f5a2f' : '#2a6d3a'} roughness={1} />
            </mesh>
          </group>
        ))))}
      </group>
      {/* horizon mountains */}
      {[-30, -10, 10, 30].map((x, i) => (
        <mesh key={x} position={[x, 3, -90]}>
          <coneGeometry args={[10 + i * 2, 10 + i * 3, 4]} />
          <meshStandardMaterial color="#24324a" roughness={1} />
        </mesh>
      ))}
    </group>
  )
}
