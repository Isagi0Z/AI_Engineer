import type { ReactNode } from 'react'

interface PanelProps {
  title: string
  subtitle?: string
  children: ReactNode
  className?: string
  actions?: ReactNode
}

export function Panel({ title, subtitle, children, className = '', actions }: PanelProps) {
  return (
    <section
      className={`flex flex-col rounded border border-[#21262d] bg-[#0d1117] ${className}`}
    >
      <header className="flex items-center justify-between border-b border-[#21262d] px-3 py-2">
        <div>
          <h2 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#58a6ff]">
            {title}
          </h2>
          {subtitle && <p className="text-[10px] text-[#8b949e]">{subtitle}</p>}
        </div>
        {actions}
      </header>
      <div className="min-h-0 flex-1 overflow-auto p-3">{children}</div>
    </section>
  )
}
