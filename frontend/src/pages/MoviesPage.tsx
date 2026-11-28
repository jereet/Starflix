import React, { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Search, Film, Star } from 'lucide-react'

const GENRES = ['Todos', 'Acción', 'Drama', 'Comedia', 'Ciencia Ficción', 'Suspenso', 'Terror']

export const MoviesPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams()
  const activeGenre = searchParams.get('genre') || 'Todos'
  const [searchTerm, setSearchTerm] = useState('')

  const handleGenreClick = (genre: string) => {
    if (genre === 'Todos') {
      searchParams.delete('genre')
      setSearchParams(searchParams)
    } else {
      searchParams.set('genre', genre)
      setSearchParams(searchParams)
    }
  }

  return (
    <div className="starflix-container py-8 md:py-12 flex-1">
      {/* Header section */}
      <div className="max-w-2xl mb-8">
        <h1 className="font-page-title text-[#D8D8D8] mb-2">
          Encontrá tu próxima favorita
        </h1>
        <p className="text-sm text-[#D8D8D8]/75">
          Explorá nuestro catálogo completo con filtros por género, búsqueda en tiempo real y fichas técnicas.
        </p>
      </div>

      {/* Search and Filters per D11.5 */}
      <div className="flex flex-col sm:flex-row gap-4 mb-8">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-[#656565]" aria-hidden="true" />
          <input
            type="search"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Buscar por título, director o actor..."
            className="w-full h-11 pl-10 pr-4 rounded-lg bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] border border-[#656565]/40 text-[#D8D8D8] placeholder-[#656565] text-sm focus:outline-none focus:border-[#732EE1] focus:ring-1 focus:ring-[#732EE1] transition-colors"
          />
        </div>
      </div>

      {/* Genre Filter Chips (pill 36px) */}
      <div className="flex flex-wrap gap-2 mb-10" role="group" aria-label="Filtro por género">
        {GENRES.map((genre) => {
          const isSelected = activeGenre === genre
          return (
            <button
              key={genre}
              onClick={() => handleGenreClick(genre)}
              className={`h-9 px-4 rounded-full text-xs font-semibold tracking-wide transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1] border ${
                isSelected
                  ? 'bg-[#732EE1] text-[#D8D8D8] border-[#732EE1] shadow-md'
                  : 'bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] text-[#D8D8D8]/75 border-[#656565]/40 hover:border-[#732EE1] hover:text-[#D8D8D8]'
              }`}
            >
              {genre}
            </button>
          )
        })}
      </div>

      {/* Placeholder Posters Grid (6/5/4/3/2 cols per D11.4) */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-6">
        {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map((id) => (
          <Link
            key={id}
            to={`/movies/${id}`}
            className="group flex flex-col rounded-xl overflow-hidden focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1]"
          >
            {/* Poster Card with 2:3 aspect ratio and 12px radius */}
            <div className="relative aspect-[2/3] w-full rounded-xl overflow-hidden bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] border border-[#656565]/30 group-hover:border-[#732EE1] transition-all">
              <div className="absolute inset-0 flex items-center justify-center text-[#656565] group-hover:scale-105 transition-transform duration-300">
                <Film className="w-12 h-12 stroke-[1.2]" />
              </div>
              
              {/* Bottom scrim */}
              <div className="absolute inset-0 bg-gradient-to-t from-[#1E1E1E] via-[#1E1E1E]/20 to-transparent opacity-80" />
              
              <div className="absolute bottom-3 left-3 right-3">
                <p className="font-card-title text-xs uppercase tracking-tight text-[#D8D8D8] font-bold line-clamp-1">
                  Película #{id}
                </p>
              </div>
            </div>

            {/* Metadata below poster */}
            <div className="pt-2 px-1">
              <p className="font-metadata text-xs text-[#D8D8D8]/75 flex items-center justify-between">
                <span>202{id % 6} • Drama</span>
                <span className="inline-flex items-center gap-1 text-[#732EE1] font-semibold">
                  <Star className="w-3 h-3 fill-current" />
                  8.{id % 9}
                </span>
              </p>
            </div>
          </Link>
        ))}
      </div>
    </div>
  )
}
