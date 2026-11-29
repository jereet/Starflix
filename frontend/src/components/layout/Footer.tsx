import React from 'react'
import { BrandLogo } from './BrandLogo'

export const Footer: React.FC = () => {
  return (
    <footer className="w-full bg-[#1E1E1E] border-t border-[#656565]/30 py-8 md:py-10 mt-auto">
      <div className="starflix-container flex items-center justify-between gap-4">
        <BrandLogo size="sm" />
        <p className="text-[11px] sm:text-xs text-[#656565] text-right leading-tight">
          © {new Date().getFullYear()} Starflix. Todos los derechos reservados.
        </p>
      </div>
    </footer>
  )
}
