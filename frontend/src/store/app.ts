import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { VehicleSpec } from '@/types/api'

export type QualityPref = 'auto' | 'low' | 'medium' | 'high'
export type MotionPref = 'system' | 'reduce' | 'full'

interface AppState {
  /** Catalog selection made on the Vehicle Selection page (not yet a registered vehicle). */
  selectedSpec: VehicleSpec | null
  selectedYear: number | null
  setSelection: (spec: VehicleSpec | null, year: number | null) => void

  /** Registered vehicle currently targeted by the diagnostic flow (id only; refetched from the API). */
  activeVehicleId: number | null
  setActiveVehicleId: (id: number | null) => void

  /** Clears everything tied to a user session (selection, active vehicle). Display preferences are kept. */
  resetSession: () => void

  quality: QualityPref
  motion: MotionPref
  setQuality: (q: QualityPref) => void
  setMotion: (m: MotionPref) => void
}

export const useApp = create<AppState>()(
  persist(
    (set) => ({
      selectedSpec: null,
      selectedYear: null,
      setSelection: (selectedSpec, selectedYear) => set({ selectedSpec, selectedYear }),
      activeVehicleId: null,
      setActiveVehicleId: (activeVehicleId) => set({ activeVehicleId }),
      resetSession: () => set({ selectedSpec: null, selectedYear: null, activeVehicleId: null }),
      quality: 'auto',
      motion: 'system',
      setQuality: (quality) => set({ quality }),
      setMotion: (motion) => set({ motion }),
    }),
    { name: 'autodiag-app', version: 1 },
  ),
)
