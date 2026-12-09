import type React from 'react'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Check, ChevronDown } from 'lucide-react'

export interface SelectOption<T extends string> {
  value: T
  label: string
}

export interface SelectProps<T extends string> {
  /** Etiqueta visible del control (también forma parte del nombre accesible del botón). */
  label: string
  value: T
  options: SelectOption<T>[]
  onChange: (value: T) => void
  /** Icono opcional a la izquierda de la etiqueta (decorativo). */
  icon?: React.ReactNode
  disabled?: boolean
  /** Alineación del panel respecto del botón desde `sm` (en mobile ocupa el ancho del botón hacia la derecha). */
  align?: 'left' | 'right'
  className?: string
}

/**
 * Desplegable de selección única con el patrón visual del `UserMenu`: pill de 36 px dentro de un
 * área táctil de 44 px y panel `bg-starflix-bg` con opciones de 44 px. Accesibilidad según el
 * patrón listbox de WAI-ARIA: botón `aria-haspopup="listbox"`, foco en la lista con
 * `aria-activedescendant`, flechas/Inicio/Fin para moverse, Enter/Espacio para elegir y
 * Escape/Tab o clic afuera para cerrar (Escape devuelve el foco al botón).
 */
export function Select<T extends string>({
  label,
  value,
  options,
  onChange,
  icon,
  disabled = false,
  align = 'right',
  className = '',
}: SelectProps<T>): React.ReactElement {
  const [isOpen, setIsOpen] = useState(false)
  const [highlightedIndex, setHighlightedIndex] = useState(0)

  const containerRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const listRef = useRef<HTMLUListElement>(null)

  const labelId = useId()
  const buttonId = useId()
  const listboxId = useId()

  const selectedIndex = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  )
  const selectedOption = options[selectedIndex]

  const close = useCallback((restoreFocus: boolean) => {
    setIsOpen(false)
    if (restoreFocus) triggerRef.current?.focus()
  }, [])

  const open = (index: number) => {
    if (disabled) return
    setHighlightedIndex(index)
    setIsOpen(true)
  }

  const select = (index: number) => {
    const option = options[index]
    if (!option) return
    close(true)
    if (option.value !== value) onChange(option.value)
  }

  // Al abrir, el foco pasa a la lista para navegar con aria-activedescendant.
  useEffect(() => {
    if (isOpen) listRef.current?.focus()
  }, [isOpen])

  // Cerrar con clic/toque fuera del control.
  useEffect(() => {
    if (!isOpen) return
    const handlePointerDown = (event: PointerEvent) => {
      if (
        containerRef.current &&
        event.target instanceof Node &&
        !containerRef.current.contains(event.target)
      ) {
        close(false)
      }
    }
    document.addEventListener('pointerdown', handlePointerDown)
    return () => document.removeEventListener('pointerdown', handlePointerDown)
  }, [isOpen, close])

  // Mantener visible la opción resaltada al navegar con teclado.
  useEffect(() => {
    if (!isOpen || !listRef.current) return
    const optionEl = listRef.current.querySelector<HTMLElement>(
      `[data-option-index="${highlightedIndex}"]`,
    )
    if (optionEl && typeof optionEl.scrollIntoView === 'function') {
      optionEl.scrollIntoView({ block: 'nearest' })
    }
  }, [isOpen, highlightedIndex])

  const handleTriggerKeyDown = (event: React.KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      open(selectedIndex)
    }
  }

  const handleListKeyDown = (event: React.KeyboardEvent<HTMLUListElement>) => {
    switch (event.key) {
      case 'ArrowDown':
        event.preventDefault()
        setHighlightedIndex((prev) => Math.min(prev + 1, options.length - 1))
        break
      case 'ArrowUp':
        event.preventDefault()
        setHighlightedIndex((prev) => Math.max(prev - 1, 0))
        break
      case 'Home':
        event.preventDefault()
        setHighlightedIndex(0)
        break
      case 'End':
        event.preventDefault()
        setHighlightedIndex(options.length - 1)
        break
      case 'Enter':
      case ' ':
        event.preventDefault()
        select(highlightedIndex)
        break
      case 'Escape':
        event.preventDefault()
        close(true)
        break
      case 'Tab':
        close(false)
        break
      default:
        break
    }
  }

  return (
    <div ref={containerRef} className={`relative inline-flex items-center gap-2 ${className}`}>
      <span
        id={labelId}
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-starflix-text-secondary"
      >
        {icon}
        <span>{label}</span>
      </span>

      <button
        ref={triggerRef}
        id={buttonId}
        type="button"
        onClick={() => (isOpen ? close(false) : open(selectedIndex))}
        onKeyDown={handleTriggerKeyDown}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-controls={listboxId}
        aria-labelledby={`${labelId} ${buttonId}`}
        disabled={disabled}
        aria-disabled={disabled || undefined}
        className={`group inline-flex items-center min-h-11 py-1 focus:outline-none ${
          disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'
        }`}
      >
        <span
          className={`flex items-center gap-2 h-9 pl-3.5 pr-3 rounded-full bg-starflix-surface border text-xs font-semibold text-starflix-text transition-colors group-focus-visible:ring-2 group-focus-visible:ring-starflix-accent ${
            isOpen
              ? 'border-starflix-accent/70 group-hover:border-starflix-accent'
              : 'border-starflix-border group-hover:border-starflix-accent'
          }`}
        >
          <span>{selectedOption?.label}</span>
          <ChevronDown
            className={`w-3.5 h-3.5 text-starflix-muted transition-transform duration-200 motion-reduce:transition-none ${
              isOpen ? 'rotate-180' : ''
            }`}
            aria-hidden="true"
          />
        </span>
      </button>

      {isOpen && (
        <ul
          ref={listRef}
          id={listboxId}
          role="listbox"
          tabIndex={-1}
          aria-labelledby={labelId}
          aria-activedescendant={`${listboxId}-option-${highlightedIndex}`}
          onKeyDown={handleListKeyDown}
          className={`absolute top-full mt-1 min-w-48 max-h-80 overflow-y-auto p-1.5 space-y-0.5 rounded-xl bg-starflix-bg border border-starflix-border shadow-lg z-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent ${
            align === 'right' ? 'right-0' : 'left-0'
          }`}
        >
          {options.map((option, index) => {
            const isSelected = option.value === value
            const isHighlighted = index === highlightedIndex
            return (
              <li
                key={option.value}
                id={`${listboxId}-option-${index}`}
                data-option-index={index}
                role="option"
                aria-selected={isSelected}
                onMouseEnter={() => setHighlightedIndex(index)}
                onClick={() => select(index)}
                className={`min-h-11 px-3 py-2 rounded-lg text-xs font-semibold flex items-center justify-between gap-3 cursor-pointer transition-colors ${
                  isSelected
                    ? 'bg-starflix-accent/20 text-starflix-text'
                    : isHighlighted
                      ? 'bg-starflix-surface text-starflix-text'
                      : 'text-starflix-text-secondary'
                } ${isHighlighted ? 'ring-1 ring-inset ring-starflix-accent' : ''}`}
              >
                <span>{option.label}</span>
                {isSelected && (
                  <Check className="w-4 h-4 text-starflix-accent shrink-0" aria-hidden="true" />
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
