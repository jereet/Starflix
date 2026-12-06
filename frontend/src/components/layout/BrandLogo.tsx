import React, { useState } from 'react'
import { Film } from 'lucide-react'

// El logo se resuelve en build-time. Si el archivo todavía no existe,
// el glob devuelve un objeto vacío y se usa el logo de respaldo.
const logoModules = import.meta.glob<string>('../../assets/logo.png', {
  eager: true,
  query: '?url',
  import: 'default',
})

const logoUrl = logoModules['../../assets/logo.png']

type BrandLogoSize = 'sm' | 'md'

const sizeClasses: Record<BrandLogoSize, { box: string; icon: string; text: string; image: string }> = {
  md: {
    box: 'w-8 h-8',
    icon: 'w-5 h-5',
    text: 'text-xl md:text-2xl',
    image: 'h-9 md:h-11',
  },
  sm: {
    box: 'w-7 h-7',
    icon: 'w-4 h-4',
    text: 'text-xl',
    image: 'h-7',
  },
}

interface BrandLogoProps {
  size?: BrandLogoSize
  className?: string
}

export const BrandLogo: React.FC<BrandLogoProps> = ({ size = 'md', className = '' }) => {
  const [imageFailed, setImageFailed] = useState(false)
  const classes = sizeClasses[size]

  return (
    <span className={`flex items-center gap-2.5 whitespace-nowrap ${className}`}>
      {logoUrl && !imageFailed ? (
        <img
          src={logoUrl}
          alt=""
          aria-hidden="true"
          className={`${classes.image} w-auto object-contain`}
          onError={() => setImageFailed(true)}
        />
      ) : (
        <span
          className={`${classes.box} rounded bg-starflix-accent flex items-center justify-center text-white shadow-md`}
        >
          <Film className={`${classes.icon} text-white`} aria-hidden="true" />
        </span>
      )}
      <span className={`${classes.text} font-black uppercase tracking-tight text-starflix-text`}>
        Star<span className="text-starflix-accent">flix</span>
      </span>
    </span>
  )
}
