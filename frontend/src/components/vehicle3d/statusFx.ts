import * as THREE from 'three'
import type { ComponentStatus } from '@/types/api'
import { COLORS } from '@/lib/domain'

const C = {
  critical: new THREE.Color(COLORS.red),
  warning: new THREE.Color(COLORS.orange),
  ok: new THREE.Color(COLORS.green),
  idle: new THREE.Color('#3b6fb8'),
}

export function statusColor(status: ComponentStatus | undefined, reveal: boolean): THREE.Color {
  if (!reveal || !status || status === 'not_evaluated') return C.idle
  return C[status]
}

/**
 * Emission recipe shared by the generic parts and by mapped GLB nodes.
 * Glow is only coloured by status when `reveal` is true (i.e. a real diagnostic result exists);
 * before that every part shows the neutral "unscanned" tint, so nothing is implied.
 */
export function applyStatus(
  mat: THREE.MeshStandardMaterial,
  status: ComponentStatus | undefined,
  reveal: boolean,
  hovered: boolean,
  selected: boolean,
  time: number,
  animate: boolean,
) {
  const col = statusColor(status, reveal)
  mat.emissive.copy(col)
  let k = 0
  if (reveal && status === 'critical') k = 1.0 + (animate ? 0.35 * Math.sin(time * 4.2) : 0.2)
  else if (reveal && status === 'warning') k = 0.75 + (animate ? 0.2 * Math.sin(time * 3) : 0.1)
  else if (reveal && status === 'ok') k = 0.28
  else k = hovered || selected ? 0.25 : 0.06
  if (hovered) k += 0.35
  if (selected) k += 0.45
  mat.emissiveIntensity = k
}
