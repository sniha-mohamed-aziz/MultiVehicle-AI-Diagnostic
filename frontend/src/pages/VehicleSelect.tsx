import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowRight, Info } from 'lucide-react'
import { api } from '@/services/api'
import { useAsync } from '@/hooks/common'
import { useApp } from '@/store/app'
import { VehicleViewer } from '@/components/vehicle3d/VehicleViewer'
import { Button, Card, DemoBadge, ErrorState, PageHeader, Skeleton } from '@/components/ui'
import { SENSOR_META } from '@/lib/domain'
import type { ComponentId } from '@/types/api'

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block"><span className="eyebrow mb-1.5 block">{label}</span>{children}</label>
}

export default function VehicleSelect() {
  const nav = useNavigate()
  const { selectedSpec, selectedYear, setSelection } = useApp()
  const [brand, setBrand] = useState(selectedSpec?.brand ?? '')
  const [model, setModel] = useState(selectedSpec?.model ?? '')
  const [year, setYear] = useState<number | ''>(selectedYear ?? '')
  const [fuel, setFuel] = useState(selectedSpec?.fuel_type ?? '')
  const [specId, setSpecId] = useState<number | ''>(selectedSpec?.id ?? '')
  const [sel, setSel] = useState<ComponentId | null>(null)

  const brands = useAsync(() => api.brands(), [])
  const models = useAsync(() => (brand ? api.models(brand) : Promise.resolve([])), [brand])
  const specs = useAsync(() => (brand && model ? api.catalog({ brand, model }) : Promise.resolve([])), [brand, model])

  const modelEntry = models.data?.find((m) => m.model === model)
  const years = useMemo(() => {
    if (!modelEntry) return [] as number[]
    return Array.from({ length: modelEntry.year_max - modelEntry.year_min + 1 }, (_, i) => modelEntry.year_max - i)
  }, [modelEntry])
  const forYear = useMemo(() => (specs.data ?? []).filter((s) => year !== '' && s.year_from <= year && s.year_to >= year), [specs.data, year])
  const fuels = useMemo(() => [...new Set(forYear.map((s) => s.fuel_type))], [forYear])
  const engines = useMemo(() => forYear.filter((s) => s.fuel_type === fuel), [forYear, fuel])
  const spec = engines.find((s) => s.id === specId) ?? null

  // keep dependent selections valid when upstream choices change
  useEffect(() => { if (fuel && !fuels.includes(fuel)) { setFuel(''); setSpecId('') } }, [fuels, fuel])
  useEffect(() => { if (specId !== '' && !engines.some((s) => s.id === specId)) setSpecId('') }, [engines, specId])
  useEffect(() => { if (engines.length === 1 && specId === '') setSpecId(engines[0].id) }, [engines, specId])

  const next = () => { if (spec && year !== '') { setSelection(spec, year); nav('/vehicles/register') } }

  return (
    <div>
      <PageHeader eyebrow="Step 1 · Vehicle" title="Select your vehicle" subtitle="Options come from the catalog database. Every choice narrows the next one, so you can only pick combinations that exist." actions={<DemoBadge title="Catalog entries are a starter set, not an official manufacturer database.">DEMO CATALOG</DemoBadge>} />
      {brands.error && <ErrorState error={brands.error} onRetry={brands.reload} />}
      {brands.loading && !brands.data && <Skeleton className="h-24" />}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <div className="space-y-5">
          <Card>
            <p className="eyebrow mb-3">Manufacturer</p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {brands.data?.map((b) => (
                <motion.button key={b.name} whileHover={{ y: -2 }} whileTap={{ scale: 0.98 }} onClick={() => { setBrand(b.name); setModel(''); setYear(''); setFuel(''); setSpecId('') }} aria-pressed={brand === b.name}
                  className={`rounded-xl border px-3 py-3 text-left transition ${brand === b.name ? 'border-volt-400 bg-volt-500/10' : 'border-white/[0.07] bg-white/[0.02] hover:border-white/20'}`}>
                  <p className="font-display text-lg font-semibold tracking-wide text-white">{b.name}</p>
                  <p className="text-[11px] text-steel-400">{b.model_count} model{b.model_count > 1 ? 's' : ''}</p>
                </motion.button>
              ))}
            </div>
          </Card>

          <Card>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Model">
                <select className="field" value={model} disabled={!brand} onChange={(e) => { setModel(e.target.value); setYear(''); setFuel(''); setSpecId('') }}>
                  <option value="">{brand ? 'Choose a model' : 'Choose a manufacturer first'}</option>
                  {models.data?.map((m) => <option key={m.model}>{m.model}</option>)}
                </select>
              </Field>
              <Field label="Year">
                <select className="field" value={year} disabled={!model} onChange={(e) => { setYear(e.target.value ? Number(e.target.value) : ''); setFuel(''); setSpecId('') }}>
                  <option value="">Choose a year</option>
                  {years.map((y) => <option key={y} value={y}>{y}</option>)}
                </select>
              </Field>
              <Field label="Fuel type">
                <select className="field" value={fuel} disabled={year === ''} onChange={(e) => { setFuel(e.target.value); setSpecId('') }}>
                  <option value="">{year !== '' && fuels.length === 0 ? 'No engines catalogued' : 'Choose fuel'}</option>
                  {fuels.map((f) => <option key={f}>{f}</option>)}
                </select>
              </Field>
              <Field label="Engine">
                <select className="field" value={specId} disabled={!fuel} onChange={(e) => setSpecId(e.target.value ? Number(e.target.value) : '')}>
                  <option value="">Choose engine</option>
                  {engines.map((s) => <option key={s.id} value={s.id}>{s.displacement_l.toFixed(1)} L · {s.engine_type} ({s.displacement_cc} cc)</option>)}
                </select>
              </Field>
            </div>
            {specs.error && <div className="mt-4"><ErrorState error={specs.error} onRetry={specs.reload} /></div>}
          </Card>

          {spec && (
            <Card>
              <p className="eyebrow mb-3">Specification & coverage</p>
              <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
                <dt className="text-steel-400">Vehicle</dt><dd className="text-right text-white">{spec.brand} {spec.model} · {year}</dd>
                <dt className="text-steel-400">Engine</dt><dd className="text-right text-white">{spec.displacement_l.toFixed(1)} L {spec.engine_type}</dd>
                <dt className="text-steel-400">Cylinders</dt><dd className="text-right text-white">{spec.cylinders}</dd>
                <dt className="text-steel-400">Fuel</dt><dd className="text-right text-white">{spec.fuel_type}</dd>
                <dt className="text-steel-400">Dataset coverage</dt><dd className="text-right text-warn">{spec.dataset_coverage.status === 'none' ? 'None yet' : spec.dataset_coverage.status}</dd>
              </dl>
              <p className="eyebrow mb-2 mt-5">Diagnostic parameters</p>
              <div className="flex flex-wrap gap-1.5">
                {spec.supported_parameters.recorded.map((k) => {
                  const analyzed = spec.supported_parameters.analyzed.includes(k)
                  return <span key={k} title={analyzed ? 'Recorded and analyzed by the DEMO rules' : 'Recorded and displayed, not analyzed'} className={`rounded-full border px-2.5 py-1 text-[11px] ${analyzed ? 'border-volt-400/50 bg-volt-500/10 text-volt-300' : 'border-white/10 text-steel-300'}`}>{SENSOR_META[k].short}</span>
                })}
              </div>
              <p className="mt-2 text-[11px] text-steel-400">Highlighted parameters are analyzed by the DEMO rules; the others are recorded and displayed only.</p>
              <div className="mt-5 rounded-xl border border-warn/25 bg-warn/[0.06] p-3">
                <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-warn"><Info size={13} />Diagnostic limitations</p>
                <ul className="list-disc space-y-1 pl-4 text-xs text-steel-300">{spec.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
              </div>
            </Card>
          )}

          <div className="flex justify-end"><Button onClick={next} disabled={!spec}>Next <ArrowRight size={16} /></Button></div>
        </div>

        <div className="xl:sticky xl:top-6 xl:self-start">
          <VehicleViewer visual={spec?.visual ?? null} vehicleName={spec ? `${spec.brand} ${spec.model}` : null} statuses={{}} reveal={false}
            recorded={spec?.supported_parameters.recorded} selected={sel} onSelect={setSel} className="h-[420px] md:h-[540px]" />
          <p className="mt-3 text-xs text-steel-400">{spec ? spec.visual.note : 'Choose a vehicle to see its specification. A generic reference body is shown until then.'}</p>
        </div>
      </div>
    </div>
  )
}
