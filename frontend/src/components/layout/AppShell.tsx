import React from 'react'
import { Outlet } from 'react-router-dom'
import { Header } from './Header'
import { Footer } from './Footer'

export const AppShell: React.FC = () => {
  return (
    <div className="min-h-screen flex flex-col bg-[#1E1E1E] text-[#D8D8D8]">
      <Header />
      <main id="main-content" className="flex-1 flex flex-col focus:outline-none">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
