import React from 'react'
import { Link } from 'react-router-dom'
import { ShieldCheck, CheckCircle2, AlertTriangle, ArrowLeft } from 'lucide-react'

export const AuditPage: React.FC = () => {
  return (
    <div className="starflix-container py-10 flex-1">
      <div className="flex items-center gap-4 mb-6">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs text-[#D8D8D8]/75 hover:text-[#D8D8D8]"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Volver al inicio</span>
        </Link>
      </div>

      <div className="flex items-center gap-3 mb-2">
        <div className="w-8 h-8 rounded bg-[#732EE1]/20 flex items-center justify-center text-[#732EE1]">
          <ShieldCheck className="w-5 h-5" />
        </div>
        <h1 className="font-page-title text-2xl md:text-3xl text-[#D8D8D8]">
          Auditoría de Curación de Datos
        </h1>
      </div>
      <p className="text-sm text-[#D8D8D8]/75 mb-8">
        Registro de anomalías saneadas, decisiones de imputación con Clean LLM y trazabilidad de cambios.
      </p>

      {/* Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 mb-10">
        <div className="p-5 rounded-xl bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] border border-[#656565]/40">
          <span className="text-xs text-[#656565] uppercase font-semibold">Películas Curadas</span>
          <p className="text-2xl font-bold text-[#D8D8D8] mt-1 tabular-nums">4,812</p>
          <div className="flex items-center gap-1 text-xs text-emerald-400 mt-2">
            <CheckCircle2 className="w-3.5 h-3.5" /> 100% verificado
          </div>
        </div>

        <div className="p-5 rounded-xl bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] border border-[#656565]/40">
          <span className="text-xs text-[#656565] uppercase font-semibold">Inferencias con LLM</span>
          <p className="text-2xl font-bold text-[#732EE1] mt-1 tabular-nums">348</p>
          <div className="flex items-center gap-1 text-xs text-[#D8D8D8]/75 mt-2">
            Confianza media: 0.94
          </div>
        </div>

        <div className="p-5 rounded-xl bg-[color-mix(in_srgb,#D8D8D8_6%,#1E1E1E)] border border-[#656565]/40">
          <span className="text-xs text-[#656565] uppercase font-semibold">Anomalías Detectadas</span>
          <p className="text-2xl font-bold text-[#D8D8D8] mt-1 tabular-nums">512</p>
          <div className="flex items-center gap-1 text-xs text-amber-400 mt-2">
            <AlertTriangle className="w-3.5 h-3.5" /> Resueltas en cold start
          </div>
        </div>
      </div>
    </div>
  )
}
