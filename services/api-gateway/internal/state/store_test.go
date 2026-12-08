package state

import (
	"net/http"
	"sync"
	"testing"
	"time"

	"starflix/api-gateway/internal/proxy"
)

func TestStoreLifecycleTransitionsAndIdempotency(t *testing.T) {
	t0 := time.Date(2026, 12, 7, 18, 0, 0, 0, time.UTC)
	t1 := t0.Add(30 * time.Second)
	t2 := t0.Add(60 * time.Second)

	store := NewStoreWithClock(func() time.Time { return t0 })

	initial := store.Snapshot()
	if initial.State != LifecycleCurating {
		t.Fatalf("estado inicial = %q, esperaba %q", initial.State, LifecycleCurating)
	}
	if !initial.Features.Catalog || initial.Features.Interactions || initial.Features.Recommendations {
		t.Errorf("features iniciales inesperadas: %+v", initial.Features)
	}

	store.ApplyCatalogCleaned(CatalogCleanedEvent{
		OccurredAt:  t1,
		DataVersion: "v1",
	})
	afterClean := store.Snapshot()
	if afterClean.State != LifecycleIndexing {
		t.Fatalf("estado tras catalog.cleaned = %q, esperaba %q", afterClean.State, LifecycleIndexing)
	}
	if afterClean.Curation.Status != CurationDone || afterClean.Recommendations.Status != RecIndexing {
		t.Errorf("subestados tras limpieza inesperados: curation=%+v rec=%+v", afterClean.Curation, afterClean.Recommendations)
	}
	if !afterClean.Features.Catalog || !afterClean.Features.Interactions || afterClean.Features.Recommendations {
		t.Errorf("features tras limpieza inesperadas: %+v", afterClean.Features)
	}
	if afterClean.DataVersion == nil || *afterClean.DataVersion != "v1" {
		t.Errorf("dataVersion = %v, esperaba v1", afterClean.DataVersion)
	}

	store.ApplyRecommendationsReady(RecommendationsReadyEvent{
		OccurredAt: t2,
		Version:    "rec-v1",
	})
	ready := store.Snapshot()
	if ready.State != LifecycleReady {
		t.Fatalf("estado tras recommendations.ready = %q, esperaba %q", ready.State, LifecycleReady)
	}
	if !ready.Features.Catalog || !ready.Features.Interactions || !ready.Features.Recommendations {
		t.Errorf("features en ready inesperadas: %+v", ready.Features)
	}
	if ready.Recommendations.Version == nil || *ready.Recommendations.Version != "rec-v1" {
		t.Errorf("recommendations.version = %v, esperaba rec-v1", ready.Recommendations.Version)
	}

	// Reentrega tardía de catalog.cleaned no debe retroceder desde ready
	store.ApplyCatalogCleaned(CatalogCleanedEvent{
		OccurredAt:  t2.Add(5 * time.Second),
		DataVersion: "v1",
	})
	afterDup := store.Snapshot()
	if afterDup.State != LifecycleReady || !afterDup.Features.Recommendations {
		t.Fatalf("evento duplicado retrocedió estado ready: %+v", afterDup)
	}
}

func TestStoreDegradedCuration(t *testing.T) {
	store := NewStore()
	store.ApplyCatalogCleaned(CatalogCleanedEvent{Status: CurationDegraded})

	snap := store.Snapshot()
	if snap.State != LifecycleDegraded || snap.Curation.Status != CurationDegraded {
		t.Fatalf("esperaba estado degraded, obtuvo: %+v", snap)
	}
	if !snap.Features.Catalog || snap.Features.Interactions || snap.Features.Recommendations {
		t.Errorf("features en degraded inesperadas: %+v", snap.Features)
	}
}

func TestStorePassiveUpstreamObservation(t *testing.T) {
	store := NewStore()

	// Respuesta parcial de catalog-service mantiene curating
	hPartial := http.Header{}
	hPartial.Set("X-Curation-Status", "running")
	store.ObserveUpstreamResponse(proxy.ServiceCatalog, http.StatusOK, hPartial)
	if got := store.Snapshot().State; got != LifecycleCurating {
		t.Fatalf("estado tras header running = %q, esperaba curating", got)
	}

	// Respuesta 423 de recommendation-service NO promociona a ready
	store.ObserveUpstreamResponse(proxy.ServiceRecommendation, http.StatusLocked, http.Header{})
	if got := store.Snapshot().State; got != LifecycleCurating {
		t.Fatalf("estado tras 423 de recomendaciones = %q, esperaba curating", got)
	}

	// Header X-Curation-Status: done promociona a indexing + interactions habilitadas
	hDone := http.Header{}
	hDone.Set("X-Curation-Status", "done")
	store.ObserveUpstreamResponse(proxy.ServiceCatalog, http.StatusOK, hDone)
	snap := store.Snapshot()
	if snap.State != LifecycleIndexing || !snap.Features.Interactions || snap.Features.Recommendations {
		t.Fatalf("estado tras header done inesperado: %+v", snap)
	}

	// Respuesta 200 de recommendation-service promociona a ready (escenario de reinicio en caliente)
	store.ObserveUpstreamResponse(proxy.ServiceRecommendation, http.StatusOK, http.Header{})
	snap = store.Snapshot()
	if snap.State != LifecycleReady || !snap.Features.Recommendations || !snap.Features.Interactions {
		t.Fatalf("estado tras 200 de recomendaciones inesperado: %+v", snap)
	}
}

func TestStoreConcurrentAccess(t *testing.T) {
	store := NewStore()
	var wg sync.WaitGroup

	for i := 0; i < 20; i++ {
		wg.Add(3)
		go func() {
			defer wg.Done()
			store.ApplyCatalogCleaned(CatalogCleanedEvent{DataVersion: "v1"})
		}()
		go func() {
			defer wg.Done()
			store.ApplyRecommendationsReady(RecommendationsReadyEvent{Version: "v1"})
		}()
		go func() {
			defer wg.Done()
			_ = store.Snapshot()
		}()
	}

	wg.Wait()
	if got := store.Snapshot().State; got != LifecycleReady {
		t.Fatalf("estado final tras concurrencia = %q, esperaba ready", got)
	}
}
