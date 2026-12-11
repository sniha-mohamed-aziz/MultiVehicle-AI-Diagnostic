import type { FaultDef, ScenarioDef } from './simulator.types'

export const FAULTS: FaultDef[] = [
  { id: 'P0300', label: 'Ratés moteur', dtc: 'P0300', description: 'RPM instable et vibrations', behavior: 'RPM oscillates, rough running' },
  { id: 'P0171', label: 'Mélange pauvre', dtc: 'P0171', description: 'Anomalie de richesse', behavior: 'Low O2 voltage, positive fuel trim effect' },
  { id: 'P0217', label: 'Surchauffe moteur', dtc: 'P0217', description: 'Température moteur élevée', behavior: 'Coolant temperature rises rapidly' },
  { id: 'P0115', label: 'Défaut température', dtc: 'P0115', description: 'Signal température incohérent', behavior: 'ECT signal becomes implausible/erratic' },
  { id: 'P0101', label: 'Débitmètre défectueux', dtc: 'P0101', description: 'Valeur MAF anormale', behavior: 'MAF reading biased vs load/RPM' },
  { id: 'P0120', label: 'Défaut accélérateur', dtc: 'P0120', description: 'Signal papillon incohérent', behavior: 'Throttle signal stuck/erratic vs pedal' },
]

export const SCENARIOS: ScenarioDef[] = [
  { id: 'healthy', label: 'Healthy Engine', description: 'No faults, nominal behavior.', faults: [] },
  { id: 'overheating', label: 'Engine Overheating', description: 'Cooling failure leading to high temp.', faults: ['P0217'] },
  { id: 'misfire', label: 'Misfire', description: 'Ignition misfire / roughness.', faults: ['P0300'] },
  { id: 'lean', label: 'Lean Fuel Mixture', description: 'Lean mixture condition.', faults: ['P0171'] },
  { id: 'maf', label: 'Faulty MAF Sensor', description: 'Air flow sensor fault.', faults: ['P0101'] },
  { id: 'throttle', label: 'Throttle Sensor Failure', description: 'Throttle position sensor fault.', faults: ['P0120'] },
]
