import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { AuditPage } from './AuditPage'
import { AppShell } from '../components/layout/AppShell'
import * as auditApi from '../api/audit'
import { createEmptyAuditCounts } from '../constants/audit'
import { getFakeApi } from '../test/fakeApi'
import { TestProviders } from '../test/TestProviders'

const LocationDisplay = () => {
  const location = useLocation()
  return (
    <output data-testid="location-full">
      {location.pathname}
      {location.search}
    </output>
  )
}

function renderAuditPage(initialEntry = '/audit') {
  return render(
    <TestProviders>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/" element={<AppShell />}>
            <Route
              path="audit"
              element={
                <>
                  <AuditPage />
                  <LocationDisplay />
                </>
              }
            />
          </Route>
        </Routes>
      </MemoryRouter>
    </TestProviders>,
  )
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('AuditPage', () => {
  it('renders macro metrics, desktop table with before/after + LLM justification, and mobile cards', async () => {
    renderAuditPage()

    expect(
      screen.getByRole('heading', { name: /panel de auditoría del catálogo/i }),
    ).toBeInTheDocument()

    // Macro metrics loaded
    expect(await screen.findByText('Curación finalizada')).toBeInTheDocument()
    const totalCard = screen.getByRole('button', { name: /total auditado/i })
    expect(within(totalCard).getByText('14')).toBeInTheDocument()

    // Desktop table shows before/after and LLM justification
    const table = await screen.findByRole('table')
    expect(within(table).getByText('2015è')).toBeInTheDocument()
    expect(within(table).getByText('2015')).toBeInTheDocument()
    expect(within(table).getAllByText(/qwen2\.5:1\.5b-instruct/i).length).toBeGreaterThanOrEqual(1)
    expect(
      within(table).getByText(/falta de profundidad emocional/i),
    ).toBeInTheDocument()

    // Mobile stacked cards container renders matching entries
    const mobileCards = screen.getByTestId('audit-mobile-cards')
    expect(within(mobileCards).getAllByRole('article')).toHaveLength(8)
  })

  it('filters entries by anomaly type chip and syncs URL', async () => {
    const user = userEvent.setup()
    renderAuditPage()

    await screen.findByRole('table')

    const filterGroup = screen.getByRole('group', {
      name: /filtrar auditoría por tipo de anomalía/i,
    })
    await user.click(within(filterGroup).getByRole('button', { name: 'Inferencia LLM' }))

    await waitFor(() => {
      expect(screen.getByTestId('location-full')).toHaveTextContent(
        '/audit?type=llm_rating_inference',
      )
    })

    const table = screen.getByRole('table')
    expect(within(table).getAllByRole('row')).toHaveLength(3) // 1 header + 2 LLM rows
    expect(within(table).queryByText('2015è')).not.toBeInTheDocument()

    await user.click(within(filterGroup).getByRole('button', { name: 'Todos' }))
    await waitFor(() => {
      expect(screen.getByTestId('location-full')).toHaveTextContent('/audit')
    })
  })

  it('paginates entries cleanly across pages', async () => {
    const user = userEvent.setup()
    renderAuditPage()

    await screen.findByRole('table')
    expect(screen.getByText(/página 1 de 2 \(14 registros\)/i)).toBeInTheDocument()

    const paginationNav = screen.getByRole('navigation', { name: /paginación de auditoría/i })
    await user.click(within(paginationNav).getByRole('button', { name: /página siguiente/i }))

    await waitFor(() => {
      expect(screen.getByTestId('location-full')).toHaveTextContent('/audit?page=2')
      expect(screen.getByText(/página 2 de 2 \(14 registros\)/i)).toBeInTheDocument()
    })

    const mobileCards = screen.getByTestId('audit-mobile-cards')
    expect(within(mobileCards).getAllByRole('article')).toHaveLength(6)
  })

  it('renders empty state with zero metrics before any curation run', async () => {
    vi.spyOn(auditApi, 'fetchAuditSummary').mockResolvedValueOnce({
      runId: null,
      curationStatus: 'pending',
      totalRecords: 0,
      byType: createEmptyAuditCounts(),
      updatedAt: null,
    })
    vi.spyOn(auditApi, 'fetchAuditEntries').mockResolvedValueOnce({
      items: [],
      page: 1,
      limit: 8,
      total: 0,
      totalPages: 0,
      hasNextPage: false,
      hasPrevPage: false,
    })

    renderAuditPage()

    expect(
      await screen.findByRole('heading', { name: /aún no hay registros de auditoría/i }),
    ).toBeInTheDocument()
    const totalCard = screen.getByRole('button', { name: /total auditado/i })
    expect(within(totalCard).getByText('0')).toBeInTheDocument()
  })

  it('shows partial metrics notice while curation is still running', async () => {
    vi.spyOn(auditApi, 'fetchAuditSummary').mockResolvedValueOnce({
      runId: 'run_live_001',
      curationStatus: 'running',
      totalRecords: 4,
      byType: { ...createEmptyAuditCounts(), invalid_year: 4 },
      updatedAt: '2026-12-04T15:00:00Z',
    })

    renderAuditPage()

    expect(await screen.findByText(/curación en curso/i)).toBeInTheDocument()
    expect(
      screen.getByText(/las métricas y los registros mostrados son parciales/i),
    ).toBeInTheDocument()
  })

  it('separates corrected and removed records for mixed anomaly types', async () => {
    vi.spyOn(auditApi, 'fetchAuditSummary').mockResolvedValueOnce({
      runId: 'run_mix_001',
      curationStatus: 'done',
      totalRecords: 1458,
      byType: {
        ...createEmptyAuditCounts(),
        invalid_date: 910,
        invalid_review_user: 444,
        spam_review: 104,
      },
      byTypeAndStatus: {
        invalid_date: { fixed: 850, removed: 60 },
        invalid_review_user: { removed: 444 },
        spam_review: { removed: 104 },
      },
      updatedAt: '2026-12-04T15:00:00Z',
    })

    renderAuditPage()

    const dateCard = await screen.findByRole('button', { name: /reseñas con fecha inválida/i })
    expect(within(dateCard).getByText('910')).toBeInTheDocument()
    expect(within(dateCard).getByText('850 corregidas · 60 eliminadas')).toBeInTheDocument()

    const userCard = screen.getByRole('button', { name: /reseñas con usuario inválido eliminadas/i })
    expect(within(userCard).getByText('444')).toBeInTheDocument()
    expect(within(userCard).queryByText(/^\d+ eliminadas/)).not.toBeInTheDocument()

    const filterGroup = screen.getByRole('group', {
      name: /filtrar auditoría por tipo de anomalía/i,
    })
    expect(within(filterGroup).getByRole('button', { name: 'Usuario inválido' })).toBeInTheDocument()
    expect(within(filterGroup).getByRole('button', { name: 'Calificaciones' })).toBeInTheDocument()
    expect(within(filterGroup).getByRole('button', { name: 'Reasignadas' })).toBeInTheDocument()
  })

  it('shows the action applied to each record', async () => {
    renderAuditPage()
    const table = await screen.findByRole('table')
    expect(within(table).getAllByText(/acción: inferido/i).length).toBeGreaterThanOrEqual(1)
    expect(within(table).getAllByText(/acción: en cuarentena/i).length).toBeGreaterThanOrEqual(1)
  })

  it('keeps /audit hidden from public header and footer navigation', async () => {
    renderAuditPage()
    await screen.findByRole('table')

    const header = screen.getByRole('banner')
    const footer = screen.getByRole('contentinfo')

    const headerAuditLinks = within(header)
      .queryAllByRole('link')
      .filter((link) => link.getAttribute('href')?.includes('audit'))
    const footerAuditLinks = within(footer)
      .queryAllByRole('link')
      .filter((link) => link.getAttribute('href')?.includes('audit'))

    expect(headerAuditLinks).toHaveLength(0)
    expect(footerAuditLinks).toHaveLength(0)
  })

  it('renders error state and recovers on retry', async () => {
    const user = userEvent.setup()
    const spy = vi
      .spyOn(auditApi, 'fetchAuditEntries')
      .mockRejectedValueOnce(new Error('No pudimos consultar el servicio de auditoría'))

    renderAuditPage()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /no pudimos consultar el servicio de auditoría/i,
    )

    spy.mockRestore()
    await user.click(screen.getByRole('button', { name: /reintentar/i }))

    expect(await screen.findByRole('table')).toBeInTheDocument()
  })

  it('polls /api/audit/summary while curationStatus is running and refreshes to the final metrics', async () => {
    vi.spyOn(auditApi, 'fetchAuditSummary')
      .mockResolvedValueOnce({
        runId: 'run_cold_001',
        curationStatus: 'running',
        totalRecords: 3,
        byType: { ...createEmptyAuditCounts(), invalid_year: 3 },
        updatedAt: '2026-12-04T15:00:00Z',
      })
      .mockResolvedValue({
        runId: 'run_cold_001',
        curationStatus: 'done',
        totalRecords: 14,
        byType: { ...createEmptyAuditCounts(), invalid_year: 2, llm_rating_inference: 2 },
        updatedAt: '2026-12-04T15:00:08Z',
      })

    renderAuditPage()

    // Initially shows partial running metrics (3)
    const totalCard = await screen.findByRole('button', { name: /total auditado/i })
    expect(within(totalCard).getByText('3')).toBeInTheDocument()

    // Automatically refreshes to final metrics (14) once curationStatus is done
    await waitFor(
      () => {
        expect(within(totalCard).getByText('14')).toBeInTheDocument()
        expect(screen.getByText('Curación finalizada')).toBeInTheDocument()
      },
      { timeout: 5_000 },
    )

    // No depende de /api/system/status
    expect(getFakeApi().requestsTo('/api/system/status')).toHaveLength(0)
  })
})
