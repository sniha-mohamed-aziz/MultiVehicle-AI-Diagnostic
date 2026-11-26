import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import { useGLTF } from '@react-three/drei'
import { useFrame, useThree, type ThreeEvent } from '@react-three/fiber'
import type { ComponentId, VisualAsset } from '@/types/api'
import { applyStatus } from './statusFx'
import { CAR_LENGTH, type V3 } from './constants'
import type { CarProps } from './GenericCar'

/**
 * Loads a REGISTERED, licensed GLB (datasets/model_assets.json). The scene is normalised to the
 * world convention (length on X, front +X, wheels on y=0). Mapped nodes become inspectable components.
 */
export function GlbCar({ visual, onAnchors, ...p }: CarProps & { visual: VisualAsset; onAnchors: (a: Partial<Record<ComponentId, V3>>, minX: number, maxX: number) => void }) {
  const gltf = useGLTF(visual.url as string, '/draco/')
  const invalidate = useThree((s) => s.invalidate)

  const { root, mats, nodeOwner, shell } = useMemo(() => {
    const root = gltf.scene.clone(true)
    const yaw = ((visual.yaw_deg ?? 90) * Math.PI) / 180
    const holder = new THREE.Group()
    holder.add(root)
    holder.rotation.y = yaw
    holder.updateMatrixWorld(true)
    const box = new THREE.Box3().setFromObject(holder)
    const size = box.getSize(new THREE.Vector3())
    const s = CAR_LENGTH / Math.max(size.x, size.z, 1e-6)
    root.scale.setScalar(s)
    holder.updateMatrixWorld(true)
    const b2 = new THREE.Box3().setFromObject(holder)
    const c = b2.getCenter(new THREE.Vector3())
    root.position.set(-c.x / 1, -b2.min.y, -c.z)
    // position is expressed in holder-local space, so rotate the offset back
    const off = new THREE.Vector3(-c.x, -b2.min.y, -c.z).applyAxisAngle(new THREE.Vector3(0, 1, 0), -yaw)
    root.position.copy(off)

    // Clone materials of mapped nodes so highlights never leak into other nodes or the cached asset.
    const mats = new Map<ComponentId, THREE.MeshStandardMaterial[]>()
    const nodeOwner = new Map<string, ComponentId>()
    for (const [cid, names] of Object.entries(visual.component_map)) {
      const list: THREE.MeshStandardMaterial[] = []
      for (const n of names) {
        const node = root.getObjectByName(n)
        if (!node) continue
        node.traverse((o) => {
          const m = o as THREE.Mesh
          if (!m.isMesh) return
          nodeOwner.set(m.uuid, cid as ComponentId)
          const src = (Array.isArray(m.material) ? m.material[0] : m.material) as THREE.MeshStandardMaterial
          const clone = src.clone()
          m.material = clone
          list.push(clone)
        })
      }
      if (list.length) mats.set(cid as ComponentId, list)
    }
    // Everything NOT mapped to a component is "shell": cloned so the X-ray fade can make it see-through.
    const shell: THREE.Material[] = []
    root.traverse((o) => {
      const m = o as THREE.Mesh
      if (!m.isMesh || nodeOwner.has(m.uuid)) return
      const clone = (Array.isArray(m.material) ? m.material[0] : m.material).clone()
      clone.transparent = true
      m.material = clone
      shell.push(clone)
    })
    return { root: holder, mats, nodeOwner, shell }
  }, [gltf, visual])

  // report anchors (bbox centres of mapped components) and bounds
  useEffect(() => {
    root.updateMatrixWorld(true)
    const anchors: Partial<Record<ComponentId, V3>> = {}
    for (const cid of mats.keys()) {
      const names = visual.component_map[cid] ?? []
      const box = new THREE.Box3()
      for (const n of names) { const o = root.getObjectByName(n); if (o) box.expandByObject(o) }
      if (!box.isEmpty()) { const c = box.getCenter(new THREE.Vector3()); anchors[cid] = [c.x, c.y, c.z] }
    }
    const all = new THREE.Box3().setFromObject(root)
    onAnchors(anchors, all.min.x, all.max.x)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [root, mats])

  useFrame((s, dt) => {
    const cur = shell[0]?.opacity ?? 1
    if (shell.length && Math.abs(cur - p.xray) > 0.002) {
      const next = THREE.MathUtils.damp(cur, p.xray, 7, dt)
      for (const m of shell) { m.opacity = next; m.depthWrite = next > 0.96 }
      invalidate()
    }
    for (const [cid, list] of mats) {
      for (const m of list) applyStatus(m, p.statuses[cid], p.reveal, p.hovered === cid, p.selected === cid, s.clock.elapsedTime, p.animate)
    }
    const pulsing = p.animate && p.reveal && Object.values(p.statuses).some((x) => x === 'critical' || x === 'warning')
    if (pulsing) invalidate()
  })
  useEffect(() => { invalidate() }, [p.statuses, p.reveal, p.hovered, p.selected, invalidate])

  const owner = (e: ThreeEvent<PointerEvent | MouseEvent>) => nodeOwner.get(e.object.uuid)
  return (
    <primitive
      object={root}
      onPointerOver={(e: ThreeEvent<PointerEvent>) => { const c = owner(e); if (c) { e.stopPropagation(); p.onHover(c); document.body.style.cursor = 'pointer' } }}
      onPointerOut={() => { p.onHover(null); document.body.style.cursor = '' }}
      onClick={(e: ThreeEvent<MouseEvent>) => { const c = owner(e); if (c) { e.stopPropagation(); p.onSelect(c) } }}
    />
  )
}
