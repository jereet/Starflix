import React, { useState, useEffect } from 'react'
import { NavLink, Link } from 'react-router-dom'
import { Film, User, ChevronDown, Menu, X } from 'lucide-react'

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
    `relative text-sm font-semibold tracking-wide transition-colors py-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1] rounded ${
      isActive
        ? 'text-[#D8D8D8] after:absolute after:bottom-0 after:left-0 after:right-0 after:h-[2px] after:bg-[#732EE1]'
        : 'text-[#D8D8D8]/75 hover:text-[#D8D8D8]'
    }`

  return (
    <header
      className={`sticky top-0 z-50 w-full bg-[#1E1E1E] transition-all duration-200 ${
        isScrolled ? 'border-b border-[#656565]/40 shadow-lg' : 'border-b border-transparent'
      }`}
    >
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-4 focus:left-4 z-50 px-4 py-2 bg-[#732EE1] text-[#D8D8D8] font-medium rounded outline-none ring-2 ring-[#732EE1]"
      >
        Saltar al contenido
      </a>

      <div className="starflix-container flex items-center justify-between h-[64px] md:h-[88px]">
        {/* Brand logo & Desktop Navigation */}
        <div className="flex items-center gap-8 md:gap-12">
          <Link
            to="/"
            className="flex items-center gap-2 text-xl md:text-2xl font-black tracking-wider text-[#D8D8D8] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1] rounded px-1"
          >
            <div className="w-8 h-8 rounded bg-[#732EE1] flex items-center justify-center text-white shadow-md">
              <Film className="w-5 h-5 text-white" aria-hidden="true" />
            </div>
            <span className="font-extrabold uppercase tracking-tight">
              Star<span className="text-[#732EE1]">flix</span>
            </span>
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
        <div className="flex items-center gap-4">
          {/* User selector pill placeholder (D11.5) */}
          <div
            className="flex items-center gap-2.5 px-3 py-1.5 rounded-full bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] border border-[#656565]/40 text-xs font-medium text-[#D8D8D8] cursor-pointer hover:border-[#732EE1] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1]"
            role="button"
            tabIndex={0}
            aria-label="Identidad activa de usuario"
          >
            <div className="w-6 h-6 rounded-full bg-[#732EE1]/30 flex items-center justify-center text-[#D8D8D8]">
              <User className="w-3.5 h-3.5" aria-hidden="true" />
            </div>
            <span className="hidden sm:inline tabular-nums">usr_0001</span>
            <ChevronDown className="w-3.5 h-3.5 text-[#656565]" aria-hidden="true" />
          </div>

          {/* Mobile hamburger button */}
          <button
            type="button"
            className="md:hidden p-2 rounded text-[#D8D8D8] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1]"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            aria-expanded={mobileMenuOpen}
            aria-label="Abrir menú de navegación"
          >
            {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </div>
      </div>

      {/* Mobile navigation panel */}
      {mobileMenuOpen && (
        <nav
          className="md:hidden border-b border-[#656565]/40 bg-[#1E1E1E] px-4 py-4 space-y-2 animate-fadeIn"
          aria-label="Navegación móvil"
        >
          <NavLink
            to="/"
            end
            onClick={() => setMobileMenuOpen(false)}
            className={({ isActive }) =>
              `block px-4 py-2.5 rounded text-sm font-semibold transition-colors ${
                isActive ? 'bg-[#732EE1] text-white' : 'text-[#D8D8D8] hover:bg-[#656565]/20'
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
                isActive ? 'bg-[#732EE1] text-white' : 'text-[#D8D8D8] hover:bg-[#656565]/20'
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
