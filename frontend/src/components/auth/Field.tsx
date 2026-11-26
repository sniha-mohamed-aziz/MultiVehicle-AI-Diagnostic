import { useId, type InputHTMLAttributes, type ReactNode } from 'react'

export function Field({ label, error, hint, ...input }: { label: string; error?: string | null; hint?: ReactNode } & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId()
  return (
    <div>
      <label htmlFor={id} className="eyebrow mb-1.5 block">{label}</label>
      <input id={id} className="field w-full" aria-invalid={!!error} aria-describedby={error ? `${id}-e` : hint ? `${id}-h` : undefined} {...input} />
      {error && <p id={`${id}-e`} role="alert" className="mt-1.5 text-xs text-crit">{error}</p>}
      {!error && hint && <div id={`${id}-h`} className="mt-1.5 text-xs text-steel-400">{hint}</div>}
    </div>
  )
}

export function FormError({ message }: { message: string | null }) {
  return message ? <p role="alert" className="rounded-xl border border-crit/40 bg-crit/10 px-3 py-2 text-sm text-crit">{message}</p> : null
}
