import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Lock } from 'lucide-react'
import { api, ApiError } from '@/services/api'
import { useApp } from '@/store/app'
import { Button, Card, PageHeader } from '@/components/ui'

type Errors = Partial<Record<'full_name' | 'cin' | 'matricule' | 'card' | 'vin' | 'year' | 'form', string>>

export default function Register() {
  const nav = useNavigate()
  const { selectedSpec: spec, selectedYear, setActiveVehicleId } = useApp()
  const [name, setName] = useState('')
  const [cin, setCin] = useState('')
  const [matricule, setMatricule] = useState('')
  const [card, setCard] = useState('')
  const [vin, setVin] = useState('')
  const [year, setYear] = useState<number>(selectedYear ?? new Date().getFullYear())
  const [errors, setErrors] = useState<Errors>({})
  const [busy, setBusy] = useState(false)

  if (!spec) return <Navigate to="/vehicles" replace />

  const validate = (): Errors => {
    const e: Errors = {}
    if (name.trim().length < 2) e.full_name = 'Enter the owner\'s full name.'
    if (!/^\d{8}$/.test(cin.trim())) e.cin = 'The CIN must be exactly 8 digits.'
    if (matricule.trim().length < 3) e.matricule = 'Enter the registration number (matricule).'
    if (card.trim().length < 3) e.card = 'Enter the registration card number.'
    if (vin.trim() && !/^[A-HJ-NPR-Z0-9]{17}$/i.test(vin.trim())) e.vin = 'A VIN has 17 characters (no I, O or Q).'
    if (year < spec.year_from || year > spec.year_to) e.year = `Catalogued for ${spec.year_from}–${spec.year_to}.`
    return e
  }

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault()
    const e = validate()
    setErrors(e)
    if (Object.keys(e).length) return
    setBusy(true)
    try {
      const customer = await api.createCustomer({ full_name: name, cin: cin.trim() })
      setCin('') // the CIN never needs to stay in client state after it has been sent
      const vehicle = await api.createVehicle({ customer_id: customer.id, spec_id: spec.id, manufacturing_year: year, matricule, registration_card_number: card, vin: vin.trim() || null })
      setActiveVehicleId(vehicle.id)
      nav('/diagnostic')
    } catch (err) {
      const map: Errors = {}
      if (err instanceof ApiError) {
        err.details?.forEach((d) => {
          const k = d.field.includes('cin') ? 'cin' : d.field.includes('full_name') ? 'full_name' : d.field.includes('matricule') ? 'matricule' : d.field.includes('registration_card') ? 'card' : d.field.includes('vin') ? 'vin' : d.field.includes('year') ? 'year' : 'form'
          map[k] = d.message
        })
        if (!Object.keys(map).length) map.form = err.message
      } else map.form = 'Unexpected error.'
      setErrors(map)
    } finally { setBusy(false) }
  }

  const input = (k: keyof Errors) => ({ 'aria-invalid': !!errors[k], 'aria-describedby': errors[k] ? `err-${k}` : undefined })
  const Err = ({ k }: { k: keyof Errors }) => errors[k] ? <p id={`err-${k}`} role="alert" className="mt-1 text-xs text-crit">{errors[k]}</p> : null

  return (
    <div>
      <PageHeader eyebrow="Step 2 · Information" title="Vehicle & owner information" subtitle="Vehicle fields come from your selection. Owner details are stored by the backend; the CIN is encrypted at rest and only ever shown masked." />
      <form onSubmit={submit} noValidate className="grid gap-5 lg:grid-cols-2">
        <Card>
          <p className="eyebrow mb-4">Owner</p>
          <div className="space-y-4">
            <label className="block"><span className="eyebrow mb-1.5 block">Full name</span><input className="field" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" {...input('full_name')} /><Err k="full_name" /></label>
            <label className="block"><span className="eyebrow mb-1.5 flex items-center gap-1.5">CIN <Lock size={11} /></span>
              <input className="field readout tracking-[0.2em]" value={cin} inputMode="numeric" maxLength={8} autoComplete="off" spellCheck={false} onChange={(e) => setCin(e.target.value.replace(/\D/g, ''))} placeholder="8 digits" {...input('cin')} />
              <Err k="cin" /><span className="mt-1 block text-[11px] text-steel-400">Sensitive: never shown in full, never on the public verification page, never logged.</span></label>
          </div>
        </Card>

        <Card>
          <p className="eyebrow mb-4">Registration</p>
          <div className="space-y-4">
            <label className="block"><span className="eyebrow mb-1.5 block">Registration number (matricule)</span><input className="field" value={matricule} onChange={(e) => setMatricule(e.target.value)} placeholder="e.g. 123 TUN 4567" autoComplete="off" {...input('matricule')} /><Err k="matricule" /></label>
            <label className="block"><span className="eyebrow mb-1.5 block">Registration card number</span><input className="field" value={card} onChange={(e) => setCard(e.target.value)} autoComplete="off" {...input('card')} /><Err k="card" /></label>
            <label className="block"><span className="eyebrow mb-1.5 block">VIN (optional)</span><input className="field uppercase" value={vin} maxLength={17} onChange={(e) => setVin(e.target.value.toUpperCase())} autoComplete="off" spellCheck={false} {...input('vin')} /><Err k="vin" /></label>
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <div className="mb-4 flex items-center justify-between"><p className="eyebrow">Selected vehicle</p><Link to="/vehicles" className="text-xs text-volt-300 hover:text-volt-400">Change</Link></div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {[['Manufacturer', spec.brand], ['Model', spec.model], ['Fuel', spec.fuel_type], ['Engine', `${spec.displacement_l.toFixed(1)} L ${spec.engine_type}`]].map(([l, v]) => (
              <div key={l}><span className="eyebrow mb-1.5 block">{l}</span><div className="field flex items-center !bg-white/[0.015] text-steel-200">{v}</div></div>
            ))}
            <label className="block"><span className="eyebrow mb-1.5 block">Manufacturing year</span>
              <input className="field" type="number" min={spec.year_from} max={spec.year_to} value={year} onChange={(e) => setYear(Number(e.target.value))} {...input('year')} /><Err k="year" /></label>
          </div>
        </Card>

        <div className="flex flex-wrap items-center justify-between gap-3 lg:col-span-2">
          <p role="alert" className="text-sm text-crit">{errors.form}</p>
          <Button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save & continue to diagnostic'}</Button>
        </div>
      </form>
    </div>
  )
}
