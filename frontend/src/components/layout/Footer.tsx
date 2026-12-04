import type React from 'react'
import { BrandLogo } from './BrandLogo'

const CURRENT_YEAR = new Date().getFullYear()

export const Footer: React.FC = () => {
  return (
    <footer className="w-full bg-starflix-bg border-t border-starflix-muted/30 py-8 md:py-10 mt-auto">
      <div className="starflix-container flex items-center justify-between gap-4">
        <BrandLogo size="sm" />
        <p className="text-xs text-starflix-text-secondary text-right leading-tight tabular-nums">
          © {CURRENT_YEAR} Starflix. Todos los derechos reservados.
        </p>
      </div>
    </footer>
  )
}
