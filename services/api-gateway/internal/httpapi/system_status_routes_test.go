package httpapi

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/messaging"
	"starflix/api-gateway/internal/proxy"
	"starflix/api-gateway/internal/state"
)

func fetchStatus(t *testing.T, router http.Handler) (int, http.Header, state.SystemStatus) {
	t.Helper()
	req := httptest.NewRequest(http.MethodGet, "/api/system/status", nil)
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, req)

	var status state.SystemStatus
	if err := json.Unmarshal(rec.Body.Bytes(), &status); err != nil {
		t.Fatalf("JSON inválido en /api/system/status: %v (raw: %s)", err, rec.Body.String())
	}
	return rec.Code, rec.Header(), status
}

func TestSystemStatusTransitionsViaEvents(t *testing.T) {
	log := logger.New("debug", &bytes.Buffer{})
	store := state.NewStore()
	sub := messaging.NewMockSubscriber(store, log)

	router := NewRouter(RouterDeps{
		Logger:         log,
		RabbitMQStatus: sub.Status,
		SystemStatus:   store.Snapshot,
	})

	// 1. Estado inicial (arranque en frío)
	code, headers, s0 := fetchStatus(t, router)
	if code != http.StatusOK {
		t.Fatalf("status HTTP = %d, esperaba 200", code)
	}
	if headers.Get("Cache-Control") != "no-store" {
		t.Errorf("Cache-Control = %q, esperaba no-store", headers.Get("Cache-Control"))
	}
	if s0.State != state.LifecycleCurating || !s0.Features.Catalog || s0.Features.Interactions || s0.Features.Recommendations {
		t.Fatalf("estado inicial inesperado: %+v", s0)
	}

	// 2. Llega catalog.cleaned
	if _, err := sub.EmitRaw("m1", []byte(`{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-07T18:00:00Z","payload":{"dataVersion":"v1"}}`)); err != nil {
		t.Fatalf("EmitRaw catalog.cleaned falló: %v", err)
	}
	_, _, s1 := fetchStatus(t, router)
	if s1.State != state.LifecycleIndexing || !s1.Features.Interactions || s1.Features.Recommendations {
		t.Fatalf("estado tras catalog.cleaned inesperado: %+v", s1)
	}

	// 3. Llega recommendations.ready
	if _, err := sub.EmitRaw("m2", []byte(`{"version":1,"type":"recommendations.ready","occurredAt":"2026-12-07T18:01:00Z","payload":{"version":"rec-v1"}}`)); err != nil {
		t.Fatalf("EmitRaw recommendations.ready falló: %v", err)
	}
	_, _, s2 := fetchStatus(t, router)
	if s2.State != state.LifecycleReady || !s2.Features.Recommendations || !s2.Features.Interactions || !s2.Features.Catalog {
		t.Fatalf("estado tras recommendations.ready inesperado: %+v", s2)
	}
}

func TestSystemStatusRestartDoesNotBlockRoutingAndUpdatesPassively(t *testing.T) {
	log := logger.New("debug", &bytes.Buffer{})
	store := state.NewStore()

	catalogServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("X-Catalog-Partial", "false")
		w.Header().Set("X-Curation-Status", "done")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"items":[],"partial":false,"curationStatus":"done"}`))
	}))
	defer catalogServer.Close()

	recServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"items":[],"strategy":"popular","userId":null}`))
	}))
	defer recServer.Close()

	proxyClient := proxy.NewClient(proxy.ClientOptions{
		Upstreams: config.UpstreamsConfig{
			CatalogURL:        catalogServer.URL,
			RecommendationURL: recServer.URL,
			DefaultTimeout:    2 * time.Second,
			AITimeout:         5 * time.Second,
		},
		Logger:   log,
		Observer: store.ObserveUpstreamResponse,
	})

	router := NewRouter(RouterDeps{
		Logger:         log,
		Proxy:          proxyClient,
		RabbitMQStatus: func() string { return "mock" },
		SystemStatus:   store.Snapshot,
	})

	// Aunque el Gateway acaba de arrancar ("curating"), nunca bloquea las rutas
	moviesRec := httptest.NewRecorder()
	router.ServeHTTP(moviesRec, httptest.NewRequest(http.MethodGet, "/api/movies", nil))
	if moviesRec.Code != http.StatusOK {
		t.Fatalf("GET /api/movies = %d, esperaba 200", moviesRec.Code)
	}

	_, _, sAfterCatalog := fetchStatus(t, router)
	if sAfterCatalog.State != state.LifecycleIndexing || !sAfterCatalog.Features.Interactions {
		t.Fatalf("esperaba estado indexing tras observar X-Curation-Status: done, obtuvo: %+v", sAfterCatalog)
	}

	recRec := httptest.NewRecorder()
	router.ServeHTTP(recRec, httptest.NewRequest(http.MethodGet, "/api/recommendations", nil))
	if recRec.Code != http.StatusOK {
		t.Fatalf("GET /api/recommendations = %d, esperaba 200", recRec.Code)
	}

	_, _, sAfterRec := fetchStatus(t, router)
	if sAfterRec.State != state.LifecycleReady || !sAfterRec.Features.Recommendations {
		t.Fatalf("esperaba estado ready tras observar 200 de recomendaciones, obtuvo: %+v", sAfterRec)
	}
}
