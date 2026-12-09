package httpapi

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/proxy"
)

func newAuditAIRouter(t *testing.T, cleaningURL, aiURL string, defaultTimeout, aiTimeout time.Duration) http.Handler {
	t.Helper()
	if defaultTimeout <= 0 {
		defaultTimeout = 2 * time.Second
	}
	if aiTimeout <= 0 {
		aiTimeout = 5 * time.Second
	}
	log := logger.New("debug", &bytes.Buffer{})
	proxyClient := proxy.NewClient(proxy.ClientOptions{
		Upstreams: config.UpstreamsConfig{
			CleaningURL:    cleaningURL,
			AIURL:          aiURL,
			DefaultTimeout: defaultTimeout,
			AITimeout:      aiTimeout,
		},
		Logger: log,
	})
	return NewRouter(RouterDeps{
		Logger:         log,
		Proxy:          proxyClient,
		RabbitMQStatus: func() string { return "connected" },
	})
}

func TestAuditRoutes(t *testing.T) {
	var hits atomic.Int32
	var gotPath string
	var gotQuery url.Values

	cleaningServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		gotPath = r.URL.Path
		gotQuery = r.URL.Query()
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)

		if r.URL.Path == "/internal/audit/summary" {
			_, _ = w.Write([]byte(`{"runId":"run_1","curationStatus":"done","totalRecords":42,"byType":{},"updatedAt":"2026-12-07T00:00:00Z"}`))
			return
		}
		_, _ = w.Write([]byte(`{"items":[],"page":1,"limit":8,"total":0,"totalPages":0,"hasNextPage":false,"hasPrevPage":false}`))
	}))

	router := newAuditAIRouter(t, cleaningServer.URL, "http://127.0.0.1:1", 2*time.Second, 5*time.Second)

	t.Run("GET /api/audit/summary deriva a cleaning-service", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/audit/summary", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
		if gotPath != "/internal/audit/summary" {
			t.Errorf("path = %q, esperaba /internal/audit/summary", gotPath)
		}
	})

	t.Run("GET /api/audit/entries reenvía type, page y limit válidos", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/audit/entries?type=llm_rating_inference&page=2&limit=8&extra=no", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
		if gotPath != "/internal/audit/entries" {
			t.Errorf("path = %q, esperaba /internal/audit/entries", gotPath)
		}
		if gotQuery.Get("type") != "llm_rating_inference" || gotQuery.Get("page") != "2" || gotQuery.Get("limit") != "8" {
			t.Errorf("query inesperada: %v", gotQuery)
		}
		if gotQuery.Has("extra") {
			t.Errorf("no debería reenviar parámetro fuera de contrato: %v", gotQuery)
		}
	})

	t.Run("GET /api/audit/entries rechaza type o paginación inválidos sin llamar upstream", func(t *testing.T) {
		before := hits.Load()
		for _, target := range []string{
			"/api/audit/entries?type=no_existe",
			"/api/audit/entries?page=0",
			"/api/audit/entries?limit=101",
		} {
			req := httptest.NewRequest(http.MethodGet, target, nil)
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != http.StatusBadRequest {
				t.Errorf("%s: status = %d, esperaba 400", target, rec.Code)
			}
			var errResp ErrorResponse
			if err := json.Unmarshal(rec.Body.Bytes(), &errResp); err != nil {
				t.Fatalf("JSON 400 inválido: %v", err)
			}
			if errResp.Error.Code != CodeBadUserInput {
				t.Errorf("code = %q, esperaba %q", errResp.Error.Code, CodeBadUserInput)
			}
		}
		if hits.Load() != before {
			t.Errorf("cleaning-service recibió %d llamadas ante entradas inválidas", hits.Load()-before)
		}
	})

	cleaningServer.Close()

	t.Run("cleaning-service caído responde 503", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/audit/summary", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusServiceUnavailable {
			t.Fatalf("status = %d, esperaba 503", rec.Code)
		}
	})
}

func TestAIRoutesAndIsolatedDegradation(t *testing.T) {
	var aiHits atomic.Int32
	var gotPath string
	var gotBody string
	var delayMs atomic.Int64

	cleaningServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"curationStatus":"done","totalRecords":0}`))
	}))
	defer cleaningServer.Close()

	aiServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		aiHits.Add(1)
		gotPath = r.URL.Path
		b, _ := io.ReadAll(r.Body)
		gotBody = string(b)

		if d := delayMs.Load(); d > 0 {
			select {
			case <-time.After(time.Duration(d) * time.Millisecond):
			case <-r.Context().Done():
				return
			}
		}

		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		if r.URL.Path == "/internal/ai/translate" {
			_, _ = w.Write([]byte(`{"translatedText":"Un cazador de replicantes.","cached":false}`))
			return
		}
		_, _ = w.Write([]byte(`{"reply":"Te recomiendo Blade Runner.","movies":[]}`))
	}))

	router := newAuditAIRouter(t, cleaningServer.URL, aiServer.URL, 40*time.Millisecond, 250*time.Millisecond)

	t.Run("POST /api/ai/translate reenvía payload y respeta AITimeout más amplio", func(t *testing.T) {
		delayMs.Store(100) // mayor que DefaultTimeout (40ms) pero menor que AITimeout (250ms)
		defer delayMs.Store(0)

		payload := `{"text":"A blade runner.","targetLanguage":"es","preserveTitle":true}`
		req := httptest.NewRequest(http.MethodPost, "/api/ai/translate", strings.NewReader(payload))
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200 (body: %s)", rec.Code, rec.Body.String())
		}
		if gotPath != "/internal/ai/translate" || gotBody != payload {
			t.Errorf("upstream recibió path=%q body=%q", gotPath, gotBody)
		}
	})

	t.Run("POST /api/ai/chat válido deriva a ai-service", func(t *testing.T) {
		payload := `{"message":"Recomiéndame ciencia ficción","userId":"usr_0042"}`
		req := httptest.NewRequest(http.MethodPost, "/api/ai/chat", strings.NewReader(payload))
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
		if gotPath != "/internal/ai/chat" || gotBody != payload {
			t.Errorf("upstream recibió path=%q body=%q", gotPath, gotBody)
		}
	})

	t.Run("payloads inválidos de IA se rechazan con 400 sin llamar a ai-service", func(t *testing.T) {
		before := aiHits.Load()
		cases := []struct {
			path string
			body string
		}{
			{path: "/api/ai/translate", body: `{"text":"Hello"}`},
			{path: "/api/ai/translate", body: `{"targetLanguage":"es"}`},
			{path: "/api/ai/chat", body: `{"message":"   "}`},
			{path: "/api/ai/chat", body: `{"message":"hola","userId":"usr_0000"}`},
		}
		for _, tc := range cases {
			req := httptest.NewRequest(http.MethodPost, tc.path, strings.NewReader(tc.body))
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != http.StatusBadRequest {
				t.Errorf("%s (%s): status = %d, esperaba 400", tc.path, tc.body, rec.Code)
			}
		}
		if aiHits.Load() != before {
			t.Errorf("ai-service recibió %d llamadas ante payloads inválidos", aiHits.Load()-before)
		}
	})

	aiServer.Close()

	t.Run("ai-service caído responde 503 sin afectar otras rutas", func(t *testing.T) {
		aiReq := httptest.NewRequest(http.MethodPost, "/api/ai/chat", strings.NewReader(`{"message":"hola"}`))
		aiRec := httptest.NewRecorder()
		router.ServeHTTP(aiRec, aiReq)
		if aiRec.Code != http.StatusServiceUnavailable {
			t.Fatalf("status IA = %d, esperaba 503", aiRec.Code)
		}

		auditReq := httptest.NewRequest(http.MethodGet, "/api/audit/summary", nil)
		auditRec := httptest.NewRecorder()
		router.ServeHTTP(auditRec, auditReq)
		if auditRec.Code != http.StatusOK {
			t.Fatalf("status audit = %d, esperaba 200 mientras ai-service está caído", auditRec.Code)
		}
	})
}
