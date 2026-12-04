import type React from 'react'

export interface InfoCardRow {
  label: string
  value: React.ReactNode
}

export interface InfoCardProps {
  title: string
  rows: InfoCardRow[]
}

export const InfoCard: React.FC<InfoCardProps> = ({ title, rows }) => {
  if (rows.length === 0) return null

  return (
    <aside
      aria-label={title}
      className="p-6 rounded-xl bg-starflix-surface border border-starflix-border space-y-4 h-fit"
    >
      <h2 className="font-card-title text-sm uppercase text-starflix-text font-bold tracking-wide">
        {title}
      </h2>
      <dl className="space-y-2.5 text-xs">
        {rows.map((row) => (
          <div
            key={row.label}
            className="flex items-start justify-between gap-4 py-1.5 border-b border-starflix-muted/20 last:border-b-0"
          >
            <dt className="text-starflix-text-secondary shrink-0">{row.label}</dt>
            <dd className="text-starflix-text text-right font-medium tabular-nums break-words min-w-0">
              {row.value}
            </dd>
          </div>
        ))}
      </dl>
    </aside>
  )
}
