package state

import (
	"net/http"
	"strings"
	"sync"
	"time"

	"starflix/api-gateway/internal/proxy"
)

const (
	LifecycleCurating = "curating"
	LifecycleCurated  = "curated"
	LifecycleIndexing = "indexing"
	LifecycleReady    = "ready"
	LifecycleDegraded = "degraded"
)

const (
	CurationPending  = "pending"
	CurationRunning  = "running"
	CurationDone     = "done"
	CurationDegraded = "degraded"
)

const (
	RecPending  = "pending"
	RecIndexing = "indexing"
	RecReady    = "ready"
	RecDegraded = "degraded"
)

// SystemFeatures indica qué capacidades están habilitadas en el frontend.
type SystemFeatures struct {
	Catalog         bool `json:"catalog"`
	Recommendations bool `json:"recommendations"`
	Interactions    bool `json:"interactions"`
}

// SystemCurationStatus describe el estado de la curación del catálogo.
type SystemCurationStatus struct {
	Status     string  `json:"status"`
	StartedAt  *string `json:"startedAt"`
	FinishedAt *string `json:"finishedAt"`
}

// SystemRecommendationsStatus describe el estado de indexación del recomendador.
type SystemRecommendationsStatus struct {
	Status    string  `json:"status"`
	IndexedAt *string `json:"indexedAt"`
	Version   *string `json:"version"`
}

// SystemStatus refleja exactamente el contrato consumido por frontend/src/types/system.ts.
type SystemStatus struct {
	State           string                      `json:"state"`
	Curation        SystemCurationStatus        `json:"curation"`
	Recommendations SystemRecommendationsStatus `json:"recommendations"`
	Features        SystemFeatures              `json:"features"`
	DataVersion     *string                     `json:"dataVersion"`
	UpdatedAt       string                      `json:"updatedAt"`
}

// CatalogCleanedEvent transporta los metadatos relevantes del evento catalog.cleaned.
type CatalogCleanedEvent struct {
	OccurredAt  time.Time
	DataVersion string
	Status      string // "done" (default) o "degraded"
}

// RecommendationsReadyEvent transporta los metadatos relevantes del evento recommendations.ready.
type RecommendationsReadyEvent struct {
	OccurredAt  time.Time
	Version     string
	DataVersion string
}

// Store mantiene en memoria el aviso liviano de habilitación de funcionalidades sin consultar a Repository.
type Store struct {
	mu     sync.RWMutex
	now    func() time.Time
	status SystemStatus
}

// NewStore inicializa el estado en arranque en frío ("curating") con catálogo siempre disponible.
func NewStore() *Store {
	return NewStoreWithClock(time.Now)
}

// NewStoreWithClock permite inyectar el reloj en tests deterministas.
func NewStoreWithClock(clock func() time.Time) *Store {
	if clock == nil {
		clock = time.Now
	}
	started := formatTime(clock())
	return &Store{
		now: clock,
		status: SystemStatus{
			State: LifecycleCurating,
			Curation: SystemCurationStatus{
				Status:     CurationRunning,
				StartedAt:  strPtr(started),
				FinishedAt: nil,
			},
			Recommendations: SystemRecommendationsStatus{
				Status:    RecPending,
				IndexedAt: nil,
				Version:   nil,
			},
			Features: SystemFeatures{
				Catalog:         true,
				Recommendations: false,
				Interactions:    false,
			},
			DataVersion: nil,
			UpdatedAt:   started,
		},
	}
}

// Snapshot devuelve una copia inmutable y segura del estado actual del sistema.
func (s *Store) Snapshot() SystemStatus {
	s.mu.RLock()
	defer s.mu.RUnlock()

	cp := s.status
	cp.Curation.StartedAt = cloneStrPtr(s.status.Curation.StartedAt)
	cp.Curation.FinishedAt = cloneStrPtr(s.status.Curation.FinishedAt)
	cp.Recommendations.IndexedAt = cloneStrPtr(s.status.Recommendations.IndexedAt)
	cp.Recommendations.Version = cloneStrPtr(s.status.Recommendations.Version)
	cp.DataVersion = cloneStrPtr(s.status.DataVersion)
	return cp
}

// ApplyCatalogCleaned aplica la notificación de fin de curación sin hacer retroceder un estado ya operativo.
func (s *Store) ApplyCatalogCleaned(ev CatalogCleanedEvent) {
	s.mu.Lock()
	defer s.mu.Unlock()

	ts := s.resolveTimestamp(ev.OccurredAt)

	if v := strings.TrimSpace(ev.DataVersion); v != "" {
		s.status.DataVersion = strPtr(v)
	}

	if strings.EqualFold(strings.TrimSpace(ev.Status), CurationDegraded) {
		if s.status.State == LifecycleReady {
			return
		}
		s.status.State = LifecycleDegraded
		s.status.Curation.Status = CurationDegraded
		s.status.Curation.FinishedAt = strPtr(ts)
		s.status.Features = SystemFeatures{
			Catalog:         true,
			Recommendations: false,
			Interactions:    false,
		}
		s.status.UpdatedAt = ts
		return
	}

	s.status.Curation.Status = CurationDone
	if s.status.Curation.FinishedAt == nil {
		s.status.Curation.FinishedAt = strPtr(ts)
	}
	s.status.Features.Catalog = true
	s.status.Features.Interactions = true

	if s.status.Recommendations.Status != RecReady {
		s.status.Recommendations.Status = RecIndexing
		s.status.State = LifecycleIndexing
	} else {
		s.status.State = LifecycleReady
		s.status.Features.Recommendations = true
	}

	s.status.UpdatedAt = ts
}

// ApplyRecommendationsReady marca el sistema como plenamente operativo ("ready").
func (s *Store) ApplyRecommendationsReady(ev RecommendationsReadyEvent) {
	s.mu.Lock()
	defer s.mu.Unlock()

	ts := s.resolveTimestamp(ev.OccurredAt)

	s.status.Curation.Status = CurationDone
	if s.status.Curation.FinishedAt == nil {
		s.status.Curation.FinishedAt = strPtr(ts)
	}

	s.status.Recommendations.Status = RecReady
	s.status.Recommendations.IndexedAt = strPtr(ts)
	if v := strings.TrimSpace(ev.Version); v != "" {
		s.status.Recommendations.Version = strPtr(v)
	}

	if dv := strings.TrimSpace(ev.DataVersion); dv != "" {
		s.status.DataVersion = strPtr(dv)
	} else if s.status.DataVersion == nil && s.status.Recommendations.Version != nil {
		s.status.DataVersion = cloneStrPtr(s.status.Recommendations.Version)
	}

	s.status.State = LifecycleReady
	s.status.Features = SystemFeatures{
		Catalog:         true,
		Recommendations: true,
		Interactions:    true,
	}
	s.status.UpdatedAt = ts
}

// ObserveUpstreamResponse actualiza el estado de forma pasiva al observar respuestas operativas
// de los microservicios (evita retrocesos tras un reinicio del Gateway sin consultar a Repository).
func (s *Store) ObserveUpstreamResponse(service proxy.Service, statusCode int, headers http.Header) {
	if statusCode < http.StatusOK || statusCode >= http.StatusMultipleChoices {
		return
	}

	switch service {
	case proxy.ServiceCatalog:
		curationHeader := strings.ToLower(strings.TrimSpace(headers.Get("X-Curation-Status")))
		switch curationHeader {
		case CurationDone:
			s.mu.RLock()
			alreadyDone := s.status.Curation.Status == CurationDone
			s.mu.RUnlock()
			if !alreadyDone {
				s.ApplyCatalogCleaned(CatalogCleanedEvent{
					OccurredAt: s.now(),
					Status:     CurationDone,
				})
			}
		case CurationDegraded:
			s.mu.RLock()
			canMarkDegraded := s.status.State != LifecycleReady && s.status.Curation.Status != CurationDone
			s.mu.RUnlock()
			if canMarkDegraded {
				s.ApplyCatalogCleaned(CatalogCleanedEvent{
					OccurredAt: s.now(),
					Status:     CurationDegraded,
				})
			}
		}

	case proxy.ServiceRecommendation:
		s.mu.RLock()
		alreadyReady := s.status.State == LifecycleReady
		s.mu.RUnlock()
		if !alreadyReady {
			s.ApplyRecommendationsReady(RecommendationsReadyEvent{
				OccurredAt: s.now(),
			})
		}
	}
}

func (s *Store) resolveTimestamp(t time.Time) string {
	if t.IsZero() {
		return formatTime(s.now())
	}
	return formatTime(t)
}

func formatTime(t time.Time) string {
	return t.UTC().Format(time.RFC3339)
}

func strPtr(v string) *string {
	cp := v
	return &cp
}

func cloneStrPtr(p *string) *string {
	if p == nil {
		return nil
	}
	return strPtr(*p)
}
