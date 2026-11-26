// Mirrors the backend Pydantic schemas (backend/app/schemas). Keep in sync with /openapi.json.

export type Severity = 'none' | 'info' | 'warning' | 'critical'
export type ComponentId = 'engine' | 'cooling' | 'intake' | 'fuel' | 'exhaust' | 'ecu'
export type ComponentStatus = 'ok' | 'warning' | 'critical' | 'not_evaluated'
export type DataSource = 'simulated' | 'dataset' | 'wokwi' | 'obd_emulator' | 'real'   // 'real' is never produced by this simulation-only build
export type SensorKey =
  | 'rpm' | 'coolant_temp_c' | 'engine_load_pct' | 'speed_kmh' | 'throttle_pct'
  | 'maf_gps' | 'map_kpa' | 'fuel_pressure_kpa' | 'o2_b1s1_v' | 'o2_b1s2_v'

export type SensorSample = Partial<Record<SensorKey, number | null>>
export interface SensorStat { mean: number; min: number; max: number; std: number; count: number; unit: string }
export interface Localized { en: string; fr: string }

export interface Page<T> { items: T[]; total: number; limit: number; offset: number }

export interface Brand { name: string; model_count: number }
export interface ModelEntry { brand: string; model: string; year_min: number; year_max: number }

export interface VisualAsset {
  mode: 'generic' | 'exact'
  url: string | null
  component_map: Record<string, string[]>
  license: string | null
  yaw_deg?: number
  note: string
}
export interface VehicleSpec {
  id: number; brand: string; model: string; year_from: number; year_to: number
  fuel_type: string; engine_type: string; displacement_cc: number; displacement_l: number; cylinders: number
  source: string
  supported_parameters: { recorded: SensorKey[]; analyzed: SensorKey[] }
  dataset_coverage: { status: 'none' | 'partial' | 'full'; note: string }
  limitations: string[]
  visual: VisualAsset
}
export interface Customer { id: number; full_name: string; cin_masked: string; is_demo: boolean; created_at: string }
export interface Vehicle {
  id: number; spec: VehicleSpec; customer: Customer; manufacturing_year: number
  matricule: string; registration_card_number: string; vin: string | null; is_demo: boolean; created_at: string
}

export interface Evidence { parameter: string; observed: number | null; unit: string; threshold: Localized | null; note: Localized }
export interface Fault {
  id: string; title: Localized; severity: Severity; basis: 'rule' | 'dtc' | 'model'; component_ids: ComponentId[]
  related_dtc: string[]; evidence: Evidence[]; possible_causes: Localized[]; recommendations: Localized[]; confidence: number | null
}
export interface ComponentState { id: ComponentId; label: Localized; status: ComponentStatus; fault_ids: string[] }
export interface AIResult {
  provider: string; mode: 'DEMO' | 'MODEL' | 'NOT_AVAILABLE'; is_trained_model: boolean; confidence: number | null
  overall_severity: Severity; summary: Localized; faults: Fault[]; components: ComponentState[]
  analyzed_parameters: SensorKey[]; limitations: Localized[]
}
export interface DtcInfo { code: string; known: boolean; description: Localized | null }
export interface ReportBrief { id: number; reference: string; created_at: string }
export interface Diagnostic {
  id: number; vehicle: Vehicle; status: string; data_source: DataSource; scenario: string | null
  severity: Severity; fault_count: number; sample_count: number; samples: SensorSample[]
  sensor_summary: Partial<Record<SensorKey, SensorStat>>; dtc_codes: DtcInfo[]; ai_result: AIResult
  report: ReportBrief | null; is_demo: boolean; created_at: string
}
export interface DiagnosticListItem {
  id: number; created_at: string; vehicle_id: number; brand: string; model: string; year: number; matricule: string
  status: string; severity: Severity; fault_count: number; data_source: string; is_demo: boolean
  report_id: number | null; report_reference: string | null
}
export interface Stats {
  total_vehicles: number; total_sessions: number; detected_faults: number; critical_alerts: number
  severity_breakdown: Record<Severity, number>; monthly: { month: string; sessions: number; faults: number }[]
  recent: DiagnosticListItem[]; latest: Diagnostic | null; has_demo_data: boolean; ai_mode: string
}
export interface Report {
  id: number; reference: string; diagnostic_id: number; verification_code: string; verification_url: string
  pdf_sha256: string; created_at: string
}
export interface VerifyResult {
  valid: boolean; reference: string; issued_at: string; vehicle_brand: string; vehicle_model: string; vehicle_year: number
  severity: Severity; analysis_mode: string; data_source: string; integrity: 'match' | 'mismatch' | 'file_missing'
}
export interface Health {
  status: string; app: string; environment: string; database: string; ai_provider: string; ai_mode: string; firebase: string; auth_mode?: string
  data_sources: { simulated: boolean; dataset: boolean; wokwi?: boolean; obd_emulator?: boolean }
}
export interface Scenario { id: string; label: string; description: string; fuel_types: string[] }
export interface SimulatedReading { source: 'simulated'; scenario: string; seq: number; readings: SensorSample }

export type DeviceKind = 'wokwi' | 'obd_emulator'
export interface DeviceSample extends SensorSample { seq?: number | null; uptime_ms?: number | null; iat_c?: number | null; battery_v?: number | null; stft_pct?: number | null; ltft_pct?: number | null; fuel_system_status?: number | null }
export interface DeviceStatus {
  device_id: string; kind: DeviceKind; online: boolean; last_seen: string | null; seconds_since_last: number | null
  samples_buffered: number; total_received: number; dtc: string[]; pending_dtc: string[]; mil: boolean | null
  fuel_type: string | null; profile: string | null; state: string | null; latest: DeviceSample | null
}
export interface DeviceSamples { device_id: string; kind: DeviceKind; samples: DeviceSample[]; dtc: string[]; ground_truth: Record<string, unknown> | null }
export interface FromDeviceBody { vehicle_id: number; device_id: string; window?: number; max_age_s?: number }

export interface CreateDiagnosticBody {
  vehicle_id: number; data_source: DataSource; scenario?: string | null; samples: SensorSample[]; dtc_codes: string[]
}

/* ── authentication / administration ── */
export type Role = 'admin' | 'technician' | 'operator' | 'viewer'
export type AccountStatus = 'active' | 'pending' | 'disabled'
export interface Me { uid: string; email: string | null; display_name: string; role: Role; status: AccountStatus; auth_mode: 'firebase' | 'apikey' }
export interface AdminUser {
  uid: string; email: string | null; display_name: string; role: 'admin' | 'technician'; status: AccountStatus
  email_verified: boolean; created_at: string | null; last_sign_in: string | null
}
export interface ActivityEntry { id: number; uid: string; actor_name: string; action: string; entity_type: string; entity_id: string; created_at: string }
