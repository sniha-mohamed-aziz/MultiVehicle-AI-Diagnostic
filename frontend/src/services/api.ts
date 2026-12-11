import type {
  Brand, CreateDiagnosticBody, Customer, Diagnostic, DiagnosticListItem, Health, ModelEntry, Page, Report, Scenario,
  SimulatedReading, DeviceSamples, DeviceStatus, FromDeviceBody, Stats, Vehicle, VehicleSpec, VerifyResult, ActivityEntry, AdminUser, Me,
} from '@/types/api'

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '/api'
const API_KEY = (import.meta.env.VITE_API_KEY as string | undefined) ?? ''

export class ApiError extends Error {
  status: number
  code: string
  details?: { field: string; message: string }[]
  constructor(status: number, code: string, message: string, details?: { field: string; message: string }[]) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json()
    const e = body?.error
    if (e) return new ApiError(res.status, e.code ?? 'error', e.message ?? res.statusText, e.details)
  } catch { /* non-JSON */ }
  return new ApiError(res.status, 'http_error', res.statusText || `HTTP ${res.status}`)
}

/** Wired by AuthProvider (Firebase mode). In apikey mode no hooks are set and the dev key is used instead. */
export interface AuthHooks {
  getToken: (forceRefresh?: boolean) => Promise<string | null>
  /** Called when a fresh token is still rejected (session revoked / account disabled). */
  onUnauthorized?: () => void
  /** Called when the API says the account is no longer active (pending / disabled). */
  onAccountState?: () => void
}
let hooks: AuthHooks | null = null
export function setAuthHooks(h: AuthHooks | null) { hooks = h }

async function send(path: string, init: RequestInit, auth: boolean, forceToken: boolean): Promise<Response> {
  const headers: Record<string, string> = { ...(init.body ? { 'Content-Type': 'application/json' } : {}), ...(init.headers as Record<string, string> | undefined) }
  if (auth) {
    if (hooks) {
      const token = await hooks.getToken(forceToken)
      if (token) headers.Authorization = `Bearer ${token}`
    } else if (API_KEY) {
      headers['X-API-Key'] = API_KEY
    }
  }
  try {
    return await fetch(`${BASE}${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, 'network_error', 'Cannot reach the API. Is the backend running?')
  }
}

/** `auth: false` is used for public endpoints (report verification): no credentials are attached at all. */
async function raw(path: string, init: RequestInit = {}, auth = true): Promise<Response> {
  let res = await send(path, init, auth, false)
  if (res.status === 401 && auth && hooks) {
    res = await send(path, init, auth, true) // one retry with a force-refreshed token
    if (res.status === 401) hooks.onUnauthorized?.()
  }
  if (!res.ok) {
    const err = await parseError(res)
    if (res.status === 403 && (err.code === 'account_pending' || err.code === 'account_disabled')) hooks?.onAccountState?.()
    throw err
  }
  return res
}

async function json<T>(path: string, init?: RequestInit, auth = true): Promise<T> {
  return (await raw(path, init, auth)).json() as Promise<T>
}

const qs = (p: Record<string, string | number | undefined | null>) => {
  const u = new URLSearchParams()
  Object.entries(p).forEach(([k, v]) => v !== undefined && v !== null && v !== '' && u.set(k, String(v)))
  const s = u.toString()
  return s ? `?${s}` : ''
}

export const api = {
  health: () => json<Health>('/health'),
  brands: () => json<Brand[]>('/vehicles/brands'),
  models: (brand: string) => json<ModelEntry[]>(`/vehicles/models${qs({ brand })}`),
  catalog: (f: { brand?: string; model?: string; year?: number; fuel_type?: string }) => json<VehicleSpec[]>(`/vehicles/catalog${qs(f)}`),
  vehicles: (f: { q?: string; limit?: number; offset?: number } = {}) => json<Page<Vehicle>>(`/vehicles/${qs(f)}`),
  vehicle: (id: number) => json<Vehicle>(`/vehicles/${id}`),
  createCustomer: (b: { full_name: string; cin: string }) => json<Customer>('/customers/', { method: 'POST', body: JSON.stringify(b) }),
  createVehicle: (b: { customer_id: number; spec_id: number; manufacturing_year: number; matricule: string; registration_card_number: string; vin?: string | null }) =>
    json<Vehicle>('/vehicles/', { method: 'POST', body: JSON.stringify(b) }),
  stats: () => json<Stats>('/diagnostics/stats'),
  diagnostics: (f: { vehicle_id?: number; severity?: string; limit?: number; offset?: number } = {}) => json<Page<DiagnosticListItem>>(`/diagnostics/${qs(f)}`),
  diagnostic: (id: number) => json<Diagnostic>(`/diagnostics/${id}`),
  createDiagnostic: (b: CreateDiagnosticBody) => json<Diagnostic>('/diagnostics/', { method: 'POST', body: JSON.stringify(b) }),
  scenarios: () => json<Scenario[]>('/simulation/scenarios'),
  devices: (signal?: AbortSignal) => json<DeviceStatus[]>('/devices/', { signal }),

  // dashboard-controlled simulators (in-process, simulation only)
  simControlStatus: () => json<any>('/simulator-control/status'),
  obdSimStart: (b: { scenario: string; mode: string; diesel: boolean; device_id: string; extra_dtc: string[]; interval_s?: number }) =>
    json<any>('/simulator-control/obd/start', { method: 'POST', body: JSON.stringify(b) }),
  obdSimUpdate: (b: { scenario?: string; mode?: string; diesel?: boolean; extra_dtc?: string[] }) =>
    json<any>('/simulator-control/obd/update', { method: 'POST', body: JSON.stringify(b) }),
  obdSimStop: () => json<any>('/simulator-control/obd/stop', { method: 'POST' }),
  wokwiSimStart: (b: { mode: string; faults: string[]; device_id: string; interval_s?: number }) =>
    json<any>('/simulator-control/wokwi/start', { method: 'POST', body: JSON.stringify(b) }),
  wokwiSimUpdate: (b: { mode?: string; faults?: string[]; clear_dtc?: boolean }) =>
    json<any>('/simulator-control/wokwi/update', { method: 'POST', body: JSON.stringify(b) }),
  wokwiSimStop: () => json<any>('/simulator-control/wokwi/stop', { method: 'POST' }),
  deviceSamples: (id: string, limit: number, signal?: AbortSignal) => json<DeviceSamples>(`/devices/${encodeURIComponent(id)}/samples${qs({ limit })}`, { signal }),
  diagnosticFromDevice: (b: FromDeviceBody) => json<Diagnostic>('/diagnostics/from-device', { method: 'POST', body: JSON.stringify(b) }),
  reading: (scenario: string, seq: number, fuel_type: string, signal?: AbortSignal) =>
    json<SimulatedReading>(`/simulation/readings${qs({ scenario, seq, fuel_type })}`, { signal }),
  generateReport: (diagnosticId: number) => json<Report>(`/reports/generate/${diagnosticId}`, { method: 'POST' }),
  report: (id: number) => json<Report>(`/reports/${id}`),
  // public endpoint: deliberately sent WITHOUT any credential
  verify: (code: string) => json<VerifyResult>(`/reports/verify/${encodeURIComponent(code)}`, undefined, false),
  pdfBlob: async (reportId: number) => (await raw(`/reports/${reportId}/pdf`)).blob(),
  qrBlob: async (reportId: number) => (await raw(`/reports/${reportId}/qr`)).blob(),

  // account + administration (Firebase mode)
  session: (displayName?: string) => json<Me>('/auth/session', { method: 'POST', body: JSON.stringify(displayName ? { display_name: displayName } : {}) }),
  me: () => json<Me>('/auth/me'),
  updateMe: (display_name: string) => json<Me>('/auth/me', { method: 'PATCH', body: JSON.stringify({ display_name }) }),
  adminUsers: () => json<AdminUser[]>('/admin/users'),
  adminPatchUser: (uid: string, body: { role?: 'admin' | 'technician'; status?: 'active' | 'disabled' }) =>
    json<AdminUser>(`/admin/users/${encodeURIComponent(uid)}`, { method: 'PATCH', body: JSON.stringify(body) }),
  adminActivity: (limit = 30) => json<ActivityEntry[]>(`/admin/activity${qs({ limit })}`),
}

