import { useState } from 'react'
import { resolveEntityForComponent } from './binding_engine'
import { RuntimeButton, RuntimeCard } from './primitives'
import { useRuntime } from './RuntimeContext'
import { callBoundEndpoint } from './runtimeApi'

function FieldInput({ field, value, onChange, readOnly }) {
  const common =
    'w-full rounded border border-[#30363d] bg-[#010409] px-2 py-1.5 font-mono text-[11px] text-[#c9d1d9] outline-none focus:border-[#58a6ff]'
  if (field.ui_type === 'checkbox' || field.ui_type === 'boolean') {
    return (
      <input
        type="checkbox"
        checked={Boolean(value)}
        disabled={readOnly}
        onChange={(e) => onChange(e.target.checked)}
        className="accent-[#58a6ff]"
      />
    )
  }
  if (field.ui_type === 'select' && field.options?.length) {
    return (
      <select
        value={value ?? ''}
        disabled={readOnly}
        onChange={(e) => onChange(e.target.value)}
        className={common}
      >
        <option value="">—</option>
        {field.options.map((opt) => (
          <option key={String(opt.value)} value={String(opt.value)}>
            {opt.label}
          </option>
        ))}
      </select>
    )
  }
  const inputType = field.ui_type === 'number' ? 'number' : 'text'
  return (
    <input
      type={inputType}
      value={value ?? ''}
      readOnly={readOnly}
      placeholder={field.placeholder || ''}
      onChange={(e) => onChange(e.target.value)}
      className={common}
    />
  )
}

export function DynamicForm({ component, initialRecord, onSuccess }) {
  const { bindings, runId, role, publishEvent } = useRuntime()
  const [form, setForm] = useState(() => {
    const base = { ...(initialRecord || {}) }
    for (const f of component.fields || []) {
      if (base[f.field_name] === undefined && f.required) base[f.field_name] = ''
    }
    return base
  })
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  const entity = component.entity_context || resolveEntityForComponent(bindings, component.component_name)
  const binding = entity ? bindings.entities[entity] : null
  const isEdit = Boolean(initialRecord?.id)
  const endpoint = isEdit ? binding?.update : binding?.create

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!endpoint || !runId) {
      onSuccess?.(form)
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const pathParams = isEdit ? { id: String(initialRecord.id) } : null
      const res = await callBoundEndpoint(
        bindings,
        endpoint,
        runId,
        form,
        pathParams,
        role,
      )
      const saved = res.data || form
      publishEvent(`${String(entity).toLowerCase()}.${isEdit ? 'updated' : 'created'}`, {
        entity,
        entity_id: saved.id,
        payload: saved,
      })
      onSuccess?.(saved)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSubmitting(false)
    }
  }

  const sortedFields = [...(component.fields || [])].sort(
    (a, b) => (a.display_order ?? 0) - (b.display_order ?? 0),
  )

  return (
    <RuntimeCard title={component.title || component.component_name}>
      <form onSubmit={handleSubmit} className="space-y-3">
        {sortedFields.map((field) => {
          if (field.field_name === 'id' && !initialRecord) return null
          return (
            <label key={field.field_name} className="block">
              <span className="mb-0.5 block font-mono text-[10px] text-[#8b949e]">
                {field.label}
                {field.required && <span className="text-[#f85149]"> *</span>}
              </span>
              <FieldInput
                field={field}
                value={form[field.field_name]}
                readOnly={field.read_only}
                onChange={(v) => setForm((prev) => ({ ...prev, [field.field_name]: v }))}
              />
            </label>
          )
        })}
        {error && <p className="text-[10px] text-[#f85149]">{error}</p>}
        <div className="flex gap-2">
          <RuntimeButton label={submitting ? 'Saving…' : 'Save'} disabled={submitting} />
          {(component.actions || []).includes('cancel') && (
            <RuntimeButton label="Cancel" variant="danger" onClick={() => onSuccess?.(null)} />
          )}
        </div>
      </form>
    </RuntimeCard>
  )
}
