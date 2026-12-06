import type React from 'react'
import { Film } from 'lucide-react'

export interface EmptyStateProps {
  title: string
  description: string
  actionLabel?: string
  onAction?: () => void
  icon?: React.ReactNode
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  title,
  description,
  actionLabel,
  onAction,
  icon,
}) => (
  <div className="rounded-xl bg-starflix-surface border border-starflix-border px-6 py-12 text-center flex flex-col items-center gap-4">
    <div className="text-starflix-muted" aria-hidden="true">
      {icon ?? <Film className="w-10 h-10 stroke-[1.5]" />}
    </div>
    <div className="max-w-md space-y-2">
      <h2 className="font-section-title text-starflix-text">{title}</h2>
      <p className="font-body text-sm text-starflix-text-secondary">{description}</p>
    </div>
    {actionLabel && onAction && (
      <button
        type="button"
        onClick={onAction}
        className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
      >
        {actionLabel}
      </button>
    )}
  </div>
)
