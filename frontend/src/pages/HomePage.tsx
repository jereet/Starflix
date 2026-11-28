import React from 'react'
import { Link } from 'react-router-dom'
import { Play, Sparkles, Compass } from 'lucide-react'

export const HomePage: React.FC = () => {
  return (
    <div className="flex-1 flex flex-col">
      {/* Hero Section per D11.4 & D11.6 */}
      <section className="relative w-full min-h-[min(82vh,760px)] flex items-center bg-gradient-to-b from-[#1E1E1E]/40 via-[#1E1E1E]/80 to-[#1E1E1E] overflow-hidden border-b border-[#656565]/20">
        {/* Ambient glow backdrop */}
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_80%_60%_at_50%_-20%,rgba(115,46,225,0.22),rgba(30,30,30,0))]" />
        
        <div className="starflix-container relative z-10 py-16 md:py-24">
          <div className="max-w-[560px] flex flex-col gap-6">
            <div className="flex items-center gap-2">
              <span className="font-eyebrow px-3 py-1 rounded bg-[#732EE1]/20 border border-[#732EE1]/40 text-[#D8D8D8] inline-flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-[#732EE1]" aria-hidden="true" />
                TU PRÓXIMA OBSESIÓN
              </span>
            </div>

            <h1 className="font-display-title text-[#D8D8D8] tracking-tight">
              CINE SIN LÍMITES
            </h1>

            <div className="flex items-center gap-3 font-metadata text-xs md:text-sm">
              <span className="px-2 py-0.5 rounded bg-[#656565]/30 border border-[#656565]/40 text-[#D8D8D8]">
                2026
              </span>
              <span>•</span>
              <span>128 min</span>
              <span>•</span>
              <span>Ciencia Ficción, Drama</span>
              <span>•</span>
              <span className="text-[#732EE1] font-semibold">★ 8.9</span>
            </div>

            <p className="font-body text-sm md:text-base text-[#D8D8D8]/80 line-clamp-3">
              Descubrí historias que desafían la imaginación. Catálogo curado con recomendaciones
              adaptativas y sincronización en tiempo real.
            </p>

            <div className="flex flex-wrap items-center gap-4 pt-2">
              <Link
                to="/movies"
                className="h-12 px-6 rounded-md bg-[#732EE1] text-[#D8D8D8] font-semibold flex items-center gap-2 hover:bg-[#732EE1]/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1]"
              >
                <Play className="w-4 h-4 fill-current" aria-hidden="true" />
                <span>Ver ficha</span>
              </Link>
              <Link
                to="/movies"
                className="h-12 px-6 rounded-md bg-[#D8D8D8] text-[#1E1E1E] font-semibold flex items-center gap-2 hover:bg-[#D8D8D8]/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1]"
              >
                <Compass className="w-4 h-4" aria-hidden="true" />
                <span>Explorar catálogo</span>
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Mood Tiles Section per D11.6 */}
      <section className="starflix-container py-12 md:py-16">
        <div className="mb-8">
          <h2 className="font-section-title text-[#D8D8D8] mb-2">Según tu estado de ánimo</h2>
          <p className="text-sm text-[#D8D8D8]/75">Elegí un género y encontrá algo para ver ahora mismo.</p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {[
            { name: 'Acción & Aventura', query: 'Action', desc: 'Adrenalina pura' },
            { name: 'Ciencia Ficción', query: 'Sci-Fi', desc: 'Futuros y realidades alternas' },
            { name: 'Drama & Suspense', query: 'Drama', desc: 'Narrativas intensas' },
            { name: 'Comedia', query: 'Comedy', desc: 'Risas aseguradas' },
          ].map((genre) => (
            <Link
              key={genre.query}
              to={`/movies?genre=${encodeURIComponent(genre.query)}`}
              className="group relative p-6 rounded-xl bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] border border-[#656565]/40 hover:border-[#732EE1] transition-all duration-200 overflow-hidden flex flex-col justify-end min-h-[140px] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1]"
            >
              <div className="absolute top-0 right-0 w-24 h-24 bg-[#732EE1]/10 rounded-full blur-2xl group-hover:bg-[#732EE1]/20 transition-all" />
              <span className="text-xs font-semibold uppercase tracking-wider text-[#732EE1] mb-1">
                {genre.desc}
              </span>
              <h3 className="text-lg font-bold text-[#D8D8D8] group-hover:text-white transition-colors">
                {genre.name} →
              </h3>
            </Link>
          ))}
        </div>
      </section>
    </div>
  )
}
