import { Suspense, useRef } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { PerspectiveCamera, Sky } from '@react-three/drei'
import * as THREE from 'three'
import { VehicleModel } from './VehicleModel'
import { RoadEnvironment } from './RoadEnvironment'
import type { SimSnapshot } from './simulator.types'

function FollowCamera({ mode, speedKmh }: { mode: 'chase' | 'cockpit'; speedKmh: number }) {
  const { camera } = useThree()
  const target = useRef(new THREE.Vector3())
  useFrame((_, dt) => {
    const desired = mode === 'cockpit'
      ? new THREE.Vector3(0, 1.25, 0.2)
      : new THREE.Vector3(0, 3.2 + Math.min(2, speedKmh * 0.01), 7.5 + Math.min(2, speedKmh * 0.015))
    camera.position.lerp(desired, Math.min(1, dt * 2.2))
    const look = mode === 'cockpit' ? new THREE.Vector3(0, 1.0, -8) : new THREE.Vector3(0, 0.6, -6)
    target.current.lerp(look, Math.min(1, dt * 2.5))
    camera.lookAt(target.current)
  })
  return null
}

function Scene({ snap, cameraMode }: { snap: SimSnapshot; cameraMode: 'chase' | 'cockpit' }) {
  const running = snap.phase === 'running'
  return (
    <>
      <color attach="background" args={['#0a1624']} />
      <fog attach="fog" args={['#0a1624', 18, 120]} />
      <ambientLight intensity={0.45} />
      <directionalLight position={[10, 18, 8]} intensity={1.4} castShadow shadow-mapSize-width={1024} shadow-mapSize-height={1024} />
      <directionalLight position={[-8, 6, -10]} intensity={0.35} color="#7cc8ff" />
      <Sky sunPosition={[100, 25, 100]} turbidity={8} rayleigh={2} mieCoefficient={0.005} mieDirectionalG={0.8} />
      <RoadEnvironment speedKmh={snap.telemetry.speedKmh} running={running} />
      <VehicleModel speedKmh={snap.telemetry.speedKmh} braking={snap.controls.brake > 5} throttle={snap.controls.throttle} status={snap.status} />
      <FollowCamera mode={cameraMode} speedKmh={snap.telemetry.speedKmh} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, 0]} receiveShadow>
        <planeGeometry args={[300, 300]} />
        <meshStandardMaterial color="#0f1a12" />
      </mesh>
    </>
  )
}

export function VehicleScene({ snap, cameraMode }: { snap: SimSnapshot; cameraMode: 'chase' | 'cockpit' }) {
  return (
    <div className="relative h-full w-full overflow-hidden rounded-2xl border border-white/10 bg-[#08111d]">
      <Canvas shadows dpr={[1, 1.75]} gl={{ antialias: true, powerPreference: 'high-performance' }}>
        <Suspense fallback={null}>
          <PerspectiveCamera makeDefault fov={55} position={[0, 3.2, 7.5]} />
          <Scene snap={snap} cameraMode={cameraMode} />
        </Suspense>
      </Canvas>
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-[#08111d] to-transparent" />
      <div className="pointer-events-none absolute left-4 top-4 rounded-full border border-white/10 bg-black/35 px-3 py-1 text-[10px] font-bold tracking-widest text-cyan-200">
        3D LIVE SIMULATION
      </div>
    </div>
  )
}

