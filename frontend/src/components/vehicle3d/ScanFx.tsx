import { useMemo, useRef } from 'react'
import * as THREE from 'three'
import { useFrame, useThree } from '@react-three/fiber'
import type { Phase } from '@/hooks/useDiagnosticRun'

const vert = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`
const frag = `
varying vec2 vUv; uniform float uOpacity; uniform vec3 uColor;
void main(){
  float edge = smoothstep(0.0, 0.06, vUv.y) * (1.0 - smoothstep(0.94, 1.0, vUv.y));
  float side = smoothstep(0.0, 0.05, vUv.x) * (1.0 - smoothstep(0.95, 1.0, vUv.x));
  float frame = 1.0 - edge * side;                       // bright rim
  float grid = step(0.96, fract(vUv.y * 14.0)) * 0.25;  // faint scan lines
  float a = (0.10 + frame * 0.9 + grid) * uOpacity;
  gl_FragColor = vec4(uColor, a);
}`

interface Props {
  phase: Phase
  /** real acquisition progress 0..1 (samples received / target) */
  progress: number
  minX: number
  maxX: number
  animate: boolean
  onSweep: (x: number) => void
}

/**
 * Scan plane. Position during `acquiring` is driven ONLY by real sample progress;
 * during `analyzing` (request in flight, duration unknown) it sweeps back and forth — no fake percentage.
 */
export function ScanFx({ phase, progress, minX, maxX, animate, onSweep }: Props) {
  const mesh = useRef<THREE.Mesh>(null)
  const x = useRef(minX)
  const opacity = useRef(0)
  const invalidate = useThree((s) => s.invalidate)
  const uniforms = useMemo(() => ({ uOpacity: { value: 0 }, uColor: { value: new THREE.Color('#58a6ff') } }), [])

  useFrame((s, dt) => {
    const active = phase === 'acquiring' || phase === 'analyzing'
    const targetOpacity = active ? 1 : 0
    opacity.current = THREE.MathUtils.damp(opacity.current, targetOpacity, 6, dt)
    let tx = x.current
    if (phase === 'acquiring') tx = minX + (maxX - minX) * progress
    else if (phase === 'analyzing') tx = minX + (maxX - minX) * (0.5 + 0.5 * Math.sin(s.clock.elapsedTime * (animate ? 1.6 : 0)))
    x.current = animate ? THREE.MathUtils.damp(x.current, tx, 5, dt) : tx
    if (mesh.current) {
      mesh.current.position.x = x.current
      mesh.current.visible = opacity.current > 0.01
    }
    uniforms.uOpacity.value = opacity.current
    onSweep(active ? x.current : phase === 'complete' ? maxX + 1 : minX - 1)
    if (active || opacity.current > 0.01) invalidate()
  })

  return (
    <mesh ref={mesh} position={[minX, 0.85, 0]} rotation={[0, Math.PI / 2, 0]} visible={false} renderOrder={5}>
      <planeGeometry args={[2.3, 1.9]} />
      <shaderMaterial vertexShader={vert} fragmentShader={frag} uniforms={uniforms} transparent depthWrite={false} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} />
    </mesh>
  )
}
