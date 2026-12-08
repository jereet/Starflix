package httpapi

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/messaging"
	"starflix/api-gateway/internal/proxy"
	"starflix/api-gateway/internal/state"
)

// TestFrontendAPIContracts reproduce todas las llamadas de frontend/src/api/* contra los 12 endpoints
// públicos de docs/arquitectura/contratos.md + GET /health y verifica compatibilidad de payloads.
func TestFrontendAPIContracts(t *testing.T) {
	const movieID = "573a13c5f29313caabd6ee61"

	catalogSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		switch r.URL.Path {
		case "/internal/movies":
			w.Header().Set("X-Catalog-Partial", "false")
			w.Header().Set("X-Curation-Status", "done")
			_, _ = w.Write([]byte(`{"items":[{"id":"` + movieID + `","title":"Inception","year":2010,"runtime":148,"genres":["Action","Sci-Fi"],"directors":["Christopher Nolan"],"cast":["Leonardo DiCaprio"],"plot":"A thief...","fullplot":"Dom Cobb...","poster":"https://example.com/p.jpg","imdb":{"rating":8.8,"votes":1294646},"released":"2010-07-16T00:00:00Z","rated":"PG-13"}],"page":1,"limit":48,"total":1,"totalPages":1,"hasNextPage":false,"hasPrevPage":false,"partial":false,"curationStatus":"done"}`))
		case "/internal/movies/" + movieID:
			w.Header().Set("X-Catalog-Partial", "false")
			w.Header().Set("X-Curation-Status", "done")
			_, _ = w.Write([]byte(`{"id":"` + movieID + `","title":"Inception","year":2010,"runtime":148,"genres":["Action","Sci-Fi"],"directors":["Christopher Nolan"],"cast":["Leonardo DiCaprio"],"plot":"A thief...","fullplot":"Dom Cobb...","poster":"https://example.com/p.jpg","imdb":{"rating":8.8,"votes":1294646},"released":"2010-07-16T00:00:00Z","rated":"PG-13","partial":false,"curationStatus":"done"}`))
		case "/internal/movies/" + movieID + "/reviews":
			w.Header().Set("X-Catalog-Partial", "false")
			w.Header().Set("X-Curation-Status", "done")
			_, _ = w.Write([]byte(`{"items":[{"id":"64f100000000000000000001","movieId":"` + movieID + `","userId":"usr_0001","userName":"Alice","rating":5,"comment":"Great!","date":"2025-06-02T17:57:32Z","source":"dataset"}],"page":1,"limit":5,"total":1,"totalPages":1,"hasNextPage":false,"hasPrevPage":false,"partial":false,"curationStatus":"done"}`))
		case "/internal/users":
			_, _ = w.Write([]byte(`{"items":[{"id":"usr_0001","displayName":"Alice"}],"total":1}`))
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer catalogSrv.Close()

	recSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		switch r.URL.Path {
		case "/internal/recommendations":
			_, _ = w.Write([]byte(`{"items":[],"strategy":"personalized","userId":"usr_0001"}`))
		case "/internal/movies/" + movieID + "/similar":
			_, _ = w.Write([]byte(`{"items":[],"movieId":"` + movieID + `"}`))
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer recSrv.Close()

	interactionSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		if r.URL.Path == "/internal/interactions" && r.Method == http.MethodPost {
			w.WriteHeader(http.StatusAccepted)
			_, _ = w.Write([]byte(`{"interactionId":"int_001","status":"queued","movieId":"` + movieID + `","userId":"usr_0001","rating":5,"comment":"Obra maestra","queuedAt":"2026-12-07T18:00:00Z"}`))
			return
		}
		w.WriteHeader(http.StatusNotFound)
	}))
	defer interactionSrv.Close()

	cleaningSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		switch r.URL.Path {
		case "/internal/audit/summary":
			_, _ = w.Write([]byte(`{"runId":"run_1","curationStatus":"done","totalRecords":10,"byType":{"llm_rating_inference":2},"updatedAt":"2026-12-07T18:00:00Z"}`))
		case "/internal/audit/entries":
			_, _ = w.Write([]byte(`{"items":[],"page":1,"limit":8,"total":0,"totalPages":0,"hasNextPage":false,"hasPrevPage":false}`))
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer cleaningSrv.Close()

	aiSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		switch r.URL.Path {
		case "/internal/ai/translate":
			_, _ = w.Write([]byte(`{"translatedText":"Un ladrón...","cached":true}`))
		case "/internal/ai/chat":
			_, _ = w.Write([]byte(`{"reply":"Te recomiendo Inception.","movies":[]}`))
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer aiSrv.Close()

	log := logger.New("error", &bytes.Buffer{})
	store := state.NewStore()
	sub := messaging.NewMockSubscriber(store, log)
	proxyClient := proxy.NewClient(proxy.ClientOptions{
		Upstreams: config.UpstreamsConfig{
			CatalogURL:        catalogSrv.URL,
			RecommendationURL: recSrv.URL,
			InteractionURL:    interactionSrv.URL,
			CleaningURL:       cleaningSrv.URL,
			AIURL:             aiSrv.URL,
			DefaultTimeout:    2 * time.Second,
			AITimeout:         5 * time.Second,
		},
		Logger:   log,
		Observer: store.ObserveUpstreamResponse,
	})

	router := NewRouter(RouterDeps{
		Logger:         log,
		Proxy:          proxyClient,
		RabbitMQStatus: sub.Status,
		SystemStatus:   store.Snapshot,
	})

	contractCalls := []struct {
		name       string
		method     string
		target     string
		body       string
		wantStatus int
		wantKeys   []string
	}{
		{
			name:       "GET /health",
			method:     http.MethodGet,
			target:     "/health",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"status", "service", "rabbitmq"},
		},
		{
			name:       "GET /api/system/status",
			method:     http.MethodGet,
			target:     "/api/system/status",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"state", "curation", "recommendations", "features", "updatedAt"},
		},
		{
			name:       "GET /api/movies (frontend/src/api/catalog.ts)",
			method:     http.MethodGet,
			target:     "/api/movies?page=1&limit=48&q=Inception&genre=Sci-Fi",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"items", "page", "limit", "total", "totalPages", "hasNextPage", "hasPrevPage"},
		},
		{
			name:       "GET /api/movies/{id}",
			method:     http.MethodGet,
			target:     "/api/movies/" + movieID,
			wantStatus: http.StatusOK,
			wantKeys:   []string{"id", "title", "genres", "plot", "fullplot"},
		},
		{
			name:       "GET /api/movies/{id}/reviews",
			method:     http.MethodGet,
			target:     "/api/movies/" + movieID + "/reviews?page=1&limit=5",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"items", "page", "limit", "total", "totalPages", "hasNextPage", "hasPrevPage"},
		},
		{
			name:       "GET /api/users",
			method:     http.MethodGet,
			target:     "/api/users?q=usr_0001",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"items", "total"},
		},
		{
			name:       "GET /api/recommendations",
			method:     http.MethodGet,
			target:     "/api/recommendations?userId=usr_0001",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"items", "strategy", "userId"},
		},
		{
			name:       "GET /api/movies/{id}/similar",
			method:     http.MethodGet,
			target:     "/api/movies/" + movieID + "/similar",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"items", "movieId"},
		},
		{
			name:       "POST /api/interactions (snake_case desde frontend/src/api/interactions.ts)",
			method:     http.MethodPost,
			target:     "/api/interactions",
			body:       `{"movie_id":"` + movieID + `","user_id":"usr_0001","rating":5,"comment":"Obra maestra"}`,
			wantStatus: http.StatusAccepted,
			wantKeys:   []string{"interactionId", "status", "movieId", "userId", "rating", "comment", "queuedAt"},
		},
		{
			name:       "GET /api/audit/summary",
			method:     http.MethodGet,
			target:     "/api/audit/summary",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"runId", "curationStatus", "totalRecords", "byType", "updatedAt"},
		},
		{
			name:       "GET /api/audit/entries",
			method:     http.MethodGet,
			target:     "/api/audit/entries?page=1&limit=8&type=llm_rating_inference",
			wantStatus: http.StatusOK,
			wantKeys:   []string{"items", "page", "limit", "total", "totalPages", "hasNextPage", "hasPrevPage"},
		},
		{
			name:       "POST /api/ai/translate",
			method:     http.MethodPost,
			target:     "/api/ai/translate",
			body:       `{"text":"A thief who steals corporate secrets.","targetLanguage":"es"}`,
			wantStatus: http.StatusOK,
			wantKeys:   []string{"translatedText", "cached"},
		},
		{
			name:       "POST /api/ai/chat",
			method:     http.MethodPost,
			target:     "/api/ai/chat",
			body:       `{"message":"Recomiéndame ciencia ficción","userId":"usr_0001"}`,
			wantStatus: http.StatusOK,
			wantKeys:   []string{"reply", "movies"},
		},
	}

	for _, tc := range contractCalls {
		t.Run(tc.name, func(t *testing.T) {
			var bodyReader *strings.Reader
			if tc.body != "" {
				bodyReader = strings.NewReader(tc.body)
			} else {
				bodyReader = strings.NewReader("")
			}
			req := httptest.NewRequest(tc.method, tc.target, bodyReader)
			req.Header.Set("Accept", "application/json")
			if tc.body != "" {
				req.Header.Set("Content-Type", "application/json")
			}

			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != tc.wantStatus {
				t.Fatalf("status = %d, esperaba %d (body: %s)", rec.Code, tc.wantStatus, rec.Body.String())
			}
			if ct := rec.Header().Get("Content-Type"); !strings.HasPrefix(ct, "application/json") {
				t.Errorf("Content-Type = %q, esperaba application/json", ct)
			}
			if rec.Header().Get(HeaderRequestID) == "" {
				t.Errorf("falta header %s", HeaderRequestID)
			}

			var decoded map[string]any
			if err := json.Unmarshal(rec.Body.Bytes(), &decoded); err != nil {
				t.Fatalf("body no es objeto JSON válido: %v (raw: %s)", err, rec.Body.String())
			}
			for _, key := range tc.wantKeys {
				if _, ok := decoded[key]; !ok {
					t.Errorf("falta clave %q en respuesta %s", key, rec.Body.String())
				}
			}
		})
	}
}
