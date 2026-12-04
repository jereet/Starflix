import type React from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'

export interface PaginationProps {
  page: number
  totalPages: number
  totalItems: number
  onPageChange: (nextPage: number) => void
  ariaLabel?: string
  itemLabelSingular?: string
  itemLabelPlural?: string
}

function getVisiblePages(current: number, total: number): Array<number | 'ellipsis'> {
  if (total <= 5) {
    return Array.from({ length: total }, (_, index) => index + 1)
  }

  const pages: Array<number | 'ellipsis'> = [1]
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)

  if (start > 2) pages.push('ellipsis')
  for (let p = start; p <= end; p += 1) {
    pages.push(p)
  }
  if (end < total - 1) pages.push('ellipsis')
  pages.push(total)

  return pages
}

export const Pagination: React.FC<PaginationProps> = ({
  page,
  totalPages,
  totalItems,
  onPageChange,
  ariaLabel = 'Paginación del catálogo',
  itemLabelSingular = 'película',
  itemLabelPlural = 'películas',
}) => {
  if (totalPages <= 1) return null

  const canGoPrev = page > 1
  const canGoNext = page < totalPages
  const visiblePages = getVisiblePages(page, totalPages)

  return (
    <nav
      aria-label={ariaLabel}
      className="mt-10 pt-6 border-t border-starflix-muted/30 flex flex-col sm:flex-row items-center justify-between gap-4"
    >
      <p className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
        Página {page} de {totalPages} ({totalItems}{' '}
        {totalItems === 1 ? itemLabelSingular : itemLabelPlural})
      </p>

      <div className="flex items-center gap-2 flex-wrap justify-center">
        <button
          type="button"
          onClick={() => canGoPrev && onPageChange(page - 1)}
          disabled={!canGoPrev}
          aria-disabled={!canGoPrev || undefined}
          aria-label="Página anterior"
          className="h-11 px-3 sm:px-4 rounded-md bg-starflix-surface border border-starflix-border text-starflix-text text-xs font-semibold inline-flex items-center gap-1.5 hover:border-starflix-accent transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:border-starflix-border"
        >
          <ChevronLeft className="w-4 h-4" aria-hidden="true" />
          <span>Anterior</span>
        </button>

        <div className="flex items-center gap-1">
          {visiblePages.map((entry, idx) =>
            entry === 'ellipsis' ? (
              <span
                key={`ellipsis-${idx}`}
                className="w-9 h-11 inline-flex items-center justify-center text-xs text-starflix-text-secondary"
                aria-hidden="true"
              >
                …
              </span>
            ) : (
              <button
                key={entry}
                type="button"
                onClick={() => onPageChange(entry)}
                aria-current={entry === page ? 'page' : undefined}
                aria-label={`Ir a la página ${entry}`}
                className={`min-w-11 h-11 px-3 rounded-md text-xs font-semibold tabular-nums border transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent ${
                  entry === page
                    ? 'bg-starflix-accent text-starflix-text border-starflix-accent shadow-md'
                    : 'bg-starflix-surface text-starflix-text-secondary border-starflix-border hover:border-starflix-accent hover:text-starflix-text'
                }`}
              >
                {entry}
              </button>
            ),
          )}
        </div>

        <button
          type="button"
          onClick={() => canGoNext && onPageChange(page + 1)}
          disabled={!canGoNext}
          aria-disabled={!canGoNext || undefined}
          aria-label="Página siguiente"
          className="h-11 px-3 sm:px-4 rounded-md bg-starflix-surface border border-starflix-border text-starflix-text text-xs font-semibold inline-flex items-center gap-1.5 hover:border-starflix-accent transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:border-starflix-border"
        >
          <span>Siguiente</span>
          <ChevronRight className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>
    </nav>
  )
}
