import type React from 'react'
import { useEffect } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Header } from './Header'
import { StatusBanner } from './StatusBanner'
import { Footer } from './Footer'

export const AppShell: React.FC = () => {
  const { pathname, hash } = useLocation()

  useEffect(() => {
    if (!hash && typeof window !== 'undefined' && typeof window.scrollTo === 'function') {
      window.scrollTo({ top: 0, left: 0, behavior: 'auto' })
    }
  }, [pathname, hash])

  return (
    <div className="min-h-screen flex flex-col bg-starflix-bg text-starflix-text">
      <Header />
      <StatusBanner />
      <main id="main-content" className="flex-1 flex flex-col focus:outline-none">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
