import type React from 'react'
import { useEffect, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { Menu, X } from 'lucide-react'
import { BrandLogo } from './BrandLogo'
import { UserMenu } from './UserMenu'

export const Header: React.FC = () => {
  const [isScrolled, setIsScrolled] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  useEffect(() => {
    const handleScroll = () => {
      setIsScrolled(window.scrollY > 10)
    }
    window.addEventListener('scroll', handleScroll, { passive: true })
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  const navLinkClasses = ({ isActive }: { isActive: boolean }) =>
    `relative text-sm font-semibold tracking-wide transition-colors py-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded ${
      isActive
        ? 'text-starflix-text after:absolute after:bottom-0 after:left-0 after:right-0 after:h-[2px] after:bg-starflix-accent'
        : 'text-starflix-text-secondary hover:text-starflix-text'
    }`

  return (
    <header
      className={`sticky top-0 z-50 w-full bg-starflix-bg transition-all duration-200 ${
        isScrolled ? 'border-b border-starflix-border shadow-lg' : 'border-b border-transparent'
      }`}
    >
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-4 focus:left-4 z-50 px-4 py-2 bg-starflix-accent text-starflix-text font-medium rounded outline-none ring-2 ring-starflix-accent"
      >
        Saltar al contenido
      </a>

      <div className="starflix-container flex items-center justify-between h-[64px] md:h-[88px]">
        {/* Brand logo & Desktop Navigation */}
        <div className="flex items-center gap-8 md:gap-12">
          <Link
            to="/"
            className="flex items-center focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded px-1"
          >
            <BrandLogo size="md" />
          </Link>

          <nav className="hidden md:flex items-center gap-8" aria-label="Navegación principal">
            <NavLink to="/" end className={navLinkClasses}>
              Inicio
            </NavLink>
            <NavLink to="/movies" className={navLinkClasses}>
              Películas
            </NavLink>
          </nav>
        </div>

        {/* User Identity Pill & Mobile Toggle */}
        <div className="flex items-center gap-2 sm:gap-4">
          <UserMenu />

          {/* Botón de menú móvil: área táctil mínima de 44 px (ver frontend/docs/sistema-de-diseno.md §9) */}
          <button
            type="button"
            className="md:hidden min-w-11 min-h-11 inline-flex items-center justify-center rounded text-starflix-text hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-expanded={mobileMenuOpen}
            aria-label={mobileMenuOpen ? 'Cerrar menú de navegación' : 'Abrir menú de navegación'}
          >
            {mobileMenuOpen ? (
              <X className="w-6 h-6" aria-hidden="true" />
            ) : (
              <Menu className="w-6 h-6" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {/* Mobile navigation panel */}
      {mobileMenuOpen && (
        <nav
          className="md:hidden border-b border-starflix-border bg-starflix-bg px-4 py-4 space-y-2 transition-opacity duration-200 motion-reduce:transition-none"
          aria-label="Navegación móvil"
        >
          <NavLink
            to="/"
            end
            onClick={() => setMobileMenuOpen(false)}
            className={({ isActive }) =>
              `block px-4 py-2.5 rounded text-sm font-semibold transition-colors ${
                isActive
                  ? 'bg-starflix-accent text-white'
                  : 'text-starflix-text hover:bg-starflix-muted/20'
              }`
            }
          >
            Inicio
          </NavLink>
          <NavLink
            to="/movies"
            onClick={() => setMobileMenuOpen(false)}
            className={({ isActive }) =>
              `block px-4 py-2.5 rounded text-sm font-semibold transition-colors ${
                isActive
                  ? 'bg-starflix-accent text-white'
                  : 'text-starflix-text hover:bg-starflix-muted/20'
              }`
            }
          >
            Películas
          </NavLink>
        </nav>
      )}
    </header>
  )
}
