import type React from 'react'
import { Search, X } from 'lucide-react'

export interface SearchFieldProps {
  id?: string
  value: string
  onChange: (value: string) => void
  onClear?: () => void
  placeholder?: string
  label?: string
}

export const SearchField: React.FC<SearchFieldProps> = ({
  id = 'catalog-search',
  value,
  onChange,
  onClear,
  placeholder = 'Buscar películas por título...',
  label = 'Buscar películas por título',
}) => {
  return (
    <div className="relative flex-1 min-w-0">
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <Search
        className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-starflix-muted pointer-events-none"
        aria-hidden="true"
      />
      <input
        id={id}
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="w-full h-11 pl-10 pr-11 rounded-lg bg-starflix-surface border border-starflix-border text-starflix-text placeholder:text-starflix-muted text-sm focus:outline-none focus:border-starflix-accent focus:ring-1 focus:ring-starflix-accent transition-colors"
      />
      {value.length > 0 && (
        <button
          type="button"
          onClick={() => {
            onChange('')
            onClear?.()
          }}
          aria-label="Limpiar búsqueda"
          className="absolute right-0 top-1/2 -translate-y-1/2 w-11 h-11 inline-flex items-center justify-center text-starflix-text-secondary hover:text-starflix-text rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
        >
          <X className="w-4 h-4" aria-hidden="true" />
        </button>
      )}
    </div>
  )
}
