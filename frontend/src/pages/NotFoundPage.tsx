import type React from 'react'
import { Link } from 'react-router-dom'
import { Film, Home } from 'lucide-react'

export const NotFoundPage: React.FC = () => {
  return (
    <div className="starflix-container py-24 flex-1 flex flex-col items-center justify-center text-center">
      <div
        aria-hidden="true"
        className="w-16 h-16 rounded-full bg-starflix-accent/20 flex items-center justify-center text-starflix-accent mb-6"
      >
        <Film className="w-8 h-8" />
      </div>
      <h1 className="font-display-title text-starflix-text mb-4">404</h1>
      <h2 className="font-section-title text-starflix-text mb-2">Página no encontrada</h2>
      <p className="text-sm text-starflix-text-secondary max-w-md mb-8">
        La escena que estás buscando no existe o fue retirada del catálogo.
      </p>
      <Link
        to="/"
        className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
      >
        <Home className="w-4 h-4" aria-hidden="true" />
        <span>Volver al inicio</span>
      </Link>
    </div>
  )
}
