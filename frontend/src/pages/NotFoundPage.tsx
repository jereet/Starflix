import React from 'react'
import { Link } from 'react-router-dom'
import { Film, Home } from 'lucide-react'

export const NotFoundPage: React.FC = () => {
  return (
    <div className="starflix-container py-24 flex-1 flex flex-col items-center justify-center text-center">
      <div className="w-16 h-16 rounded-full bg-[#732EE1]/20 flex items-center justify-center text-[#732EE1] mb-6">
        <Film className="w-8 h-8" />
      </div>
      <h1 className="font-display-title text-5xl md:text-7xl text-[#D8D8D8] mb-4">404</h1>
      <h2 className="font-page-title text-xl md:text-2xl text-[#D8D8D8] mb-2">
        Página no encontrada
      </h2>
      <p className="text-sm text-[#D8D8D8]/75 max-w-md mb-8">
        La escena que estás buscando no existe o fue retirada del catálogo.
      </p>
      <Link
        to="/"
        className="h-12 px-6 rounded-md bg-[#732EE1] text-[#D8D8D8] font-semibold flex items-center gap-2 hover:bg-[#732EE1]/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#732EE1]"
      >
        <Home className="w-4 h-4" />
        <span>Volver al inicio</span>
      </Link>
    </div>
  )
}
