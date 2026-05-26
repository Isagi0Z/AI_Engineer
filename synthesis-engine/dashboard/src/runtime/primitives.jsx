export function RuntimePage({ children, title, className = '' }) {
  return (
    <section className={`flex min-h-0 flex-1 flex-col ${className}`}>
      {title && (
        <h2 className="mb-2 font-mono text-xs font-semibold uppercase tracking-wider text-[#58a6ff]">
          {title}
        </h2>
      )}
      <div className="min-h-0 flex-1">{children}</div>
    </section>
  )
}

export function RuntimeLayout({ children, layoutType = 'sidebar' }) {
  if (layoutType === 'sidebar') {
    return <div className="flex min-h-[420px] gap-3">{children}</div>
  }
  return <div className="flex min-h-[420px] flex-col gap-3">{children}</div>
}

export function RuntimeNavbar({ appName, status }) {
  return (
    <header className="flex items-center justify-between rounded border border-[#21262d] bg-[#0d1117] px-3 py-2">
      <span className="font-mono text-xs font-semibold text-[#c9d1d9]">{appName}</span>
      {status && (
        <span className="font-mono text-[10px] text-[#8b949e]">runtime · {status}</span>
      )}
    </header>
  )
}

export function RuntimeSidebar({ items = [], activeRoute, onNavigate }) {
  return (
    <nav className="w-44 shrink-0 rounded border border-[#21262d] bg-[#0d1117] p-2 font-mono text-[11px]">
      <p className="mb-2 px-2 text-[9px] uppercase tracking-wider text-[#484f58]">Navigation</p>
      <ul className="space-y-0.5">
        {items.map((item) => {
          const route = item.route || '/'
          const active = activeRoute === route
          return (
            <li key={`${route}-${item.component}`}>
              <button
                type="button"
                onClick={() => onNavigate?.(route, item)}
                className={`w-full rounded px-2 py-1.5 text-left transition ${
                  active
                    ? 'bg-[#388bfd26] text-[#58a6ff]'
                    : 'text-[#8b949e] hover:bg-[#161b22] hover:text-[#c9d1d9]'
                }`}
              >
                {item.label || item.component}
              </button>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}

export function RuntimeCard({ title, children, description }) {
  return (
    <div className="rounded border border-[#21262d] bg-[#0d1117] p-3">
      {title && <h3 className="mb-1 font-mono text-xs font-semibold text-[#c9d1d9]">{title}</h3>}
      {description && <p className="mb-2 text-[10px] text-[#8b949e]">{description}</p>}
      {children}
    </div>
  )
}

export function RuntimeButton({ label, onClick, variant = 'primary', disabled }) {
  const styles =
    variant === 'danger'
      ? 'border-[#f85149] text-[#f85149] hover:bg-[#da363326]'
      : variant === 'secondary'
        ? 'border-[#30363d] text-[#8b949e] hover:bg-[#161b22]'
        : 'border-[#238636] bg-[#238636] text-white hover:bg-[#2ea043]'
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={`rounded border px-2 py-1 font-mono text-[10px] disabled:opacity-50 ${styles}`}
    >
      {label}
    </button>
  )
}
