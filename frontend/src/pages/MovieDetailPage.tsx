import React from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, Star, Clock, Calendar, MessageSquare } from 'lucide-react'

export const MovieDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>()

  return (
    <div className="flex-1 flex flex-col">
      {/* Backdrop area with scrim */}
      <div className="relative w-full h-[360px] md:h-[460px] bg-[radial-gradient(ellipse_at_top,rgba(115,46,225,0.25),#1E1E1E)] border-b border-[#656565]/30">
        <div className="starflix-container h-full flex flex-col justify-between py-6">
          <Link
            to="/movies"
            className="inline-flex items-center gap-2 text-xs font-semibold text-[#D8D8D8]/75 hover:text-[#D8D8D8] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1] rounded px-2 py-1 w-fit"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Volver a películas</span>
          </Link>

          <div className="flex flex-col gap-3 max-w-2xl">
            <span className="font-eyebrow text-xs text-[#732EE1]">DETALLE DE CATÁLOGO</span>
            <h1 className="font-page-title text-3xl md:text-5xl text-[#D8D8D8]">
              Película #{id}
            </h1>
            <div className="flex items-center gap-4 text-xs font-metadata text-[#D8D8D8]/75">
              <span className="flex items-center gap-1">
                <Calendar className="w-3.5 h-3.5" /> 2024
              </span>
              <span className="flex items-center gap-1">
                <Clock className="w-3.5 h-3.5" /> 115 min
              </span>
              <span className="flex items-center gap-1 text-[#732EE1] font-semibold">
                <Star className="w-3.5 h-3.5 fill-current" /> 8.7
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Main details content */}
      <div className="starflix-container py-10 grid grid-cols-1 md:grid-cols-3 gap-10">
        <div className="md:col-span-2 space-y-6">
          <div>
            <h2 className="font-section-title text-xl text-[#D8D8D8] mb-3">Sinopsis</h2>
            <p className="font-body text-[#D8D8D8]/80 leading-relaxed text-sm md:text-base">
              Esta es una vista preliminar de la ficha cinematográfica de Starflix. En las próximas fases se conectará
              con el API Gateway para mostrar la sinopsis completa, reparto, director, y recomendaciones de películas similares.
            </p>
          </div>

          <div className="pt-6 border-t border-[#656565]/30 flex gap-4">
            <button className="h-12 px-6 rounded-md bg-[#732EE1] text-[#D8D8D8] font-semibold flex items-center gap-2 hover:bg-[#732EE1]/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1]">
              <MessageSquare className="w-4 h-4" />
              <span>Escribir reseña</span>
            </button>
          </div>
        </div>

        {/* Sidebar info */}
        <div className="p-6 rounded-xl bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] border border-[#656565]/40 space-y-4">
          <h3 className="font-card-title text-sm uppercase text-[#D8D8D8] font-bold">Ficha técnica</h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between py-1 border-b border-[#656565]/20">
              <span className="text-[#656565]">ID:</span>
              <span className="font-mono text-[#D8D8D8]">{id}</span>
            </div>
            <div className="flex justify-between py-1 border-b border-[#656565]/20">
              <span className="text-[#656565]">Género:</span>
              <span className="text-[#D8D8D8]">Drama, Misterio</span>
            </div>
            <div className="flex justify-between py-1 border-b border-[#656565]/20">
              <span className="text-[#656565]">Estado:</span>
              <span className="text-emerald-400">Curado</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
