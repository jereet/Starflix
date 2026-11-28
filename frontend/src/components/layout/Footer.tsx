import React from 'react'
import { Link } from 'react-router-dom'
import { Film } from 'lucide-react'

export const Footer: React.FC = () => {
  return (
    <footer className="w-full bg-[#1E1E1E] border-t border-[#656565]/30 py-8 md:py-12 mt-auto">
      <div className="starflix-container">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 items-start mb-8">
          <div>
            <div className="flex items-center gap-2 mb-3">
              <div className="w-7 h-7 rounded bg-[#732EE1] flex items-center justify-center text-white">
                <Film className="w-4 h-4 text-white" aria-hidden="true" />
              </div>
              <span className="text-xl font-black uppercase tracking-tight text-[#D8D8D8]">
                Star<span className="text-[#732EE1]">flix</span>
              </span>
            </div>
            <p className="text-xs text-[#D8D8D8]/75 leading-relaxed max-w-sm">
              Plataforma web de catálogo cinematográfico con recomendaciones personalizadas,
              ingesta reactiva y curación asistida.
            </p>
          </div>

          <div className="flex flex-col gap-2">
            <h4 className="text-xs uppercase tracking-wider text-[#656565] font-semibold mb-1">
              Navegación
            </h4>
            <Link
              to="/"
              className="text-xs text-[#D8D8D8]/75 hover:text-[#D8D8D8] transition-colors"
            >
              Inicio
            </Link>
            <Link
              to="/movies"
              className="text-xs text-[#D8D8D8]/75 hover:text-[#D8D8D8] transition-colors"
            >
              Explorar películas
            </Link>
            <Link
              to="/audit"
              className="text-xs text-[#D8D8D8]/50 hover:text-[#D8D8D8]/75 transition-colors"
            >
              Panel de auditoría
            </Link>
          </div>

          <div className="flex flex-col gap-2">
            <h4 className="text-xs uppercase tracking-wider text-[#656565] font-semibold mb-1">
              Plataforma
            </h4>
            <div className="flex items-center gap-2 text-xs text-[#D8D8D8]/75">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              <span>Servicio Nginx operativo</span>
            </div>
            <p className="text-[11px] text-[#656565]">
              Arquitectura de microservicios con red aislada.
            </p>
          </div>
        </div>

        <div className="pt-6 border-t border-[#656565]/20 flex flex-col sm:flex-row justify-between items-center gap-4 text-xs text-[#656565]">
          <p>© {new Date().getFullYear()} Starflix. Todos los derechos reservados.</p>
          <p className="tabular-nums">Tokens & UI Shell v1.0.0</p>
        </div>
      </div>
    </footer>
  )
}
