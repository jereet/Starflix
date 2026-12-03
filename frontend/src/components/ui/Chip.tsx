import type React from 'react'

export interface ChipProps {
  label: string
  active?: boolean
  disabled?: boolean
  onClick?: () => void
  className?: string
}

export const Chip: React.FC<ChipProps> = ({
  label,
  active = false,
  disabled = false,
  onClick,
  className = '',
}) => {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={active}
      aria-disabled={disabled || undefined}
      className={`group inline-flex items-center min-h-11 py-1 focus:outline-none ${
        disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'
      } ${className}`}
    >
      <span
        className={`h-9 px-4 rounded-full inline-flex items-center text-xs font-semibold tracking-wide border transition-all motion-reduce:transition-none group-focus-visible:ring-2 group-focus-visible:ring-starflix-accent ${
          active
            ? 'bg-starflix-accent text-starflix-text border-starflix-accent shadow-md'
            : 'bg-starflix-surface text-starflix-text-secondary border-starflix-border group-hover:border-starflix-accent group-hover:text-starflix-text'
        }`}
      >
        {label}
      </span>
    </button>
  )
}
