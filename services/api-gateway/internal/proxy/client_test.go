package proxy

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
	"time"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
)

func decodeErrorBody(t *testing.T, body []byte) (string, string) {
	t.Helper()
	var env uniformErrorEnvelope
	if err := json.Unmarshal(body, &env); err != nil {
		t.Fatalf("respuesta de error no es JSON válido: %v (raw: %s)", err, string(body))
	}
	if env.Error == nil {
		t.Fatalf("falta objeto 'error' en respuesta: %s", string(body))
	}
	return env.Error.Code, env.Error.Message
}

func TestForwardPassthroughHeadersAndQuery(t *testing.T) {
	var receivedPath string
	var receivedGenres []string
	var receivedReqID string
	var receivedAccept string

	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		receivedPath = r.URL.Path
		receivedGenres = r.URL.Query()["genre"]
		receivedReqID = r.Header.Get(headerRequestID)
		receivedAccept = r.Header.Get("Accept")

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("X-Catalog-Partial", "true")
		w.Header().Set("X-Curation-Status", "running")
		w.Header().Set("X-Powered-By", "secret-internal-framework")
		w.Header().Set("Server", "internal-node")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"items":[]}`))
	}))
	defer upstream.Close()

	client := NewClient(ClientOptions{
		Upstreams: config.UpstreamsConfig{
			CatalogURL:     upstream.URL,
			DefaultTimeout: 2 * time.Second,
			AITimeout:      5 * time.Second,
		},
		Logger: logger.New("debug", &bytes.Buffer{}),
	})

	req := httptest.NewRequest(http.MethodGet, "/api/movies?genre=Drama&genre=Sci-Fi&page=2", nil)
	rec := httptest.NewRecorder()
	rec.Header().Set(headerRequestID, "req-trace-77")

	client.Forward(rec, req, ForwardOptions{
		Service: ServiceCatalog,
		Path:    "/internal/movies",
	})

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, esperaba 200", rec.Code)
	}
	if receivedPath != "/internal/movies" {
		t.Errorf("upstream path = %q, esperaba /internal/movies", receivedPath)
	}
	if len(receivedGenres) != 2 || receivedGenres[0] != "Drama" || receivedGenres[1] != "Sci-Fi" {
		t.Errorf("upstream genres = %v, esperaba [Drama Sci-Fi]", receivedGenres)
	}
	if receivedReqID != "req-trace-77" {
		t.Errorf("upstream X-Request-Id = %q, esperaba req-trace-77", receivedReqID)
	}
	if receivedAccept != "application/json" {
		t.Errorf("upstream Accept = %q, esperaba application/json", receivedAccept)
	}
	if rec.Header().Get("Cache-Control") != "no-store" {
		t.Errorf("Cache-Control = %q, esperaba no-store", rec.Header().Get("Cache-Control"))
	}
	if rec.Header().Get("X-Catalog-Partial") != "" || rec.Header().Get("X-Curation-Status") != "" {
		t.Errorf("headers de estado de curación no deberían reenviarse: X-Catalog-Partial=%q X-Curation-Status=%q",
			rec.Header().Get("X-Catalog-Partial"), rec.Header().Get("X-Curation-Status"))
	}
	if rec.Header().Get("X-Powered-By") != "" || rec.Header().Get("Server") != "" {
		t.Errorf("headers internos filtrados al cliente: X-Powered-By=%q Server=%q",
			rec.Header().Get("X-Powered-By"), rec.Header().Get("Server"))
	}
}

func TestForwardPostAcceptedWithBody(t *testing.T) {
	var receivedBody string
	var receivedContentType string

	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		receivedContentType = r.Header.Get("Content-Type")
		b, _ := io.ReadAll(r.Body)
		receivedBody = string(b)

		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusAccepted)
		_, _ = w.Write([]byte(`{"interactionId":"int_001","status":"queued"}`))
	}))
	defer upstream.Close()

	client := NewClient(ClientOptions{
		Upstreams: config.UpstreamsConfig{
			InteractionURL: upstream.URL,
			DefaultTimeout: 2 * time.Second,
			AITimeout:      5 * time.Second,
		},
	})

	payload := []byte(`{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":5,"comment":"Excelente"}`)
	req := httptest.NewRequest(http.MethodPost, "/api/interactions", nil)
	rec := httptest.NewRecorder()

	client.Forward(rec, req, ForwardOptions{
		Service: ServiceInteraction,
		Path:    "/internal/interactions",
		Query:   url.Values{},
		Body:    payload,
	})

	if rec.Code != http.StatusAccepted {
		t.Fatalf("status = %d, esperaba 202", rec.Code)
	}
	if receivedContentType != "application/json" {
		t.Errorf("upstream Content-Type = %q, esperaba application/json", receivedContentType)
	}
	if receivedBody != string(payload) {
		t.Errorf("upstream body = %q, esperaba %q", receivedBody, string(payload))
	}
	if !strings.Contains(rec.Body.String(), `"interactionId":"int_001"`) {
		t.Errorf("body inesperado: %s", rec.Body.String())
	}
}

func TestForwardPreservesDomainErrorStatuses(t *testing.T) {
	cases := []struct {
		name   string
		status int
		code   string
		msg    string
	}{
		{name: "400 bad request", status: http.StatusBadRequest, code: "BAD_USER_INPUT", msg: "Parámetro inválido."},
		{name: "404 not found", status: http.StatusNotFound, code: "MOVIE_NOT_FOUND", msg: "La película no existe."},
		{name: "409 conflict", status: http.StatusConflict, code: "CONFLICT", msg: "Conflicto de estado."},
		{name: "423 locked", status: http.StatusLocked, code: "RECOMMENDATIONS_INDEXING", msg: "El índice de recomendaciones se está construyendo."},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.WriteHeader(tc.status)
				_ = json.NewEncoder(w).Encode(map[string]any{
					"error": map[string]string{
						"code":    tc.code,
						"message": tc.msg,
					},
				})
			}))
			defer upstream.Close()

			client := NewClient(ClientOptions{
				Upstreams: config.UpstreamsConfig{
					RecommendationURL: upstream.URL,
					DefaultTimeout:    2 * time.Second,
					AITimeout:         5 * time.Second,
				},
			})

			req := httptest.NewRequest(http.MethodGet, "/api/recommendations", nil)
			rec := httptest.NewRecorder()
			client.Forward(rec, req, ForwardOptions{
				Service: ServiceRecommendation,
				Path:    "/internal/recommendations",
			})

			if rec.Code != tc.status {
				t.Fatalf("status = %d, esperaba %d", rec.Code, tc.status)
			}
			gotCode, gotMsg := decodeErrorBody(t, rec.Body.Bytes())
			if gotCode != tc.code || gotMsg != tc.msg {
				t.Errorf("error = (%q, %q), esperaba (%q, %q)", gotCode, gotMsg, tc.code, tc.msg)
			}
		})
	}
}

func TestForwardPropagatesRetryAfterOn423(t *testing.T) {
	services := []struct {
		service Service
		path    string
	}{
		{service: ServiceRecommendation, path: "/internal/recommendations"},
		{service: ServiceInteraction, path: "/internal/interactions"},
	}

	for _, svc := range services {
		t.Run(string(svc.service), func(t *testing.T) {
			upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.Header().Set("Retry-After", "10")
				w.WriteHeader(http.StatusLocked)
				_, _ = w.Write([]byte(`{"error":{"code":"SYSTEM_NOT_READY","message":"Todavía no disponible."}}`))
			}))
			defer upstream.Close()

			client := NewClient(ClientOptions{
				Upstreams: config.UpstreamsConfig{
					RecommendationURL: upstream.URL,
					InteractionURL:    upstream.URL,
					DefaultTimeout:    2 * time.Second,
					AITimeout:         5 * time.Second,
				},
			})

			req := httptest.NewRequest(http.MethodGet, "/api/x", nil)
			rec := httptest.NewRecorder()
			client.Forward(rec, req, ForwardOptions{Service: svc.service, Path: svc.path})

			if rec.Code != http.StatusLocked {
				t.Fatalf("status = %d, esperaba 423", rec.Code)
			}
			if got := rec.Header().Get("Retry-After"); got != "10" {
				t.Errorf("Retry-After = %q, esperaba 10", got)
			}
		})
	}
}

func TestForward5xxHandling(t *testing.T) {
	t.Run("propaga 503 estructurado del upstream", func(t *testing.T) {
		upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusServiceUnavailable)
			_, _ = w.Write([]byte(`{"error":{"code":"REPOSITORY_UNAVAILABLE","message":"Repository no disponible."}}`))
		}))
		defer upstream.Close()

		client := NewClient(ClientOptions{
			Upstreams: config.UpstreamsConfig{
				CatalogURL:     upstream.URL,
				DefaultTimeout: 2 * time.Second,
			},
		})

		req := httptest.NewRequest(http.MethodGet, "/api/movies", nil)
		rec := httptest.NewRecorder()
		client.Forward(rec, req, ForwardOptions{Service: ServiceCatalog, Path: "/internal/movies"})

		if rec.Code != http.StatusServiceUnavailable {
			t.Fatalf("status = %d, esperaba 503", rec.Code)
		}
		code, _ := decodeErrorBody(t, rec.Body.Bytes())
		if code != "REPOSITORY_UNAVAILABLE" {
			t.Errorf("code = %q, esperaba REPOSITORY_UNAVAILABLE", code)
		}
	})

	t.Run("normaliza 502 HTML no estructurado a 503 uniforme sin filtrar detalles", func(t *testing.T) {
		upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
			w.Header().Set("Content-Type", "text/html")
			w.WriteHeader(http.StatusBadGateway)
			_, _ = w.Write([]byte(`<html><body>Traceback: mongodb://secret-host:27017</body></html>`))
		}))
		defer upstream.Close()

		client := NewClient(ClientOptions{
			Upstreams: config.UpstreamsConfig{
				CleaningURL:    upstream.URL,
				DefaultTimeout: 2 * time.Second,
			},
			Logger: logger.New("error", &bytes.Buffer{}),
		})

		req := httptest.NewRequest(http.MethodGet, "/api/audit/summary", nil)
		rec := httptest.NewRecorder()
		client.Forward(rec, req, ForwardOptions{Service: ServiceCleaning, Path: "/internal/audit/summary"})

		if rec.Code != http.StatusServiceUnavailable {
			t.Fatalf("status = %d, esperaba 503", rec.Code)
		}
		if strings.Contains(rec.Body.String(), "secret-host") || strings.Contains(rec.Body.String(), "Traceback") {
			t.Fatalf("el body filtró detalles internos del upstream: %s", rec.Body.String())
		}
		code, _ := decodeErrorBody(t, rec.Body.Bytes())
		if code != codeUpstreamUnavailable {
			t.Errorf("code = %q, esperaba %q", code, codeUpstreamUnavailable)
		}
	})
}

func TestForwardTimeoutsAndAITimeoutDifferentiation(t *testing.T) {
	slowServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-time.After(150 * time.Millisecond):
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write([]byte(`{"answer":"ok"}`))
		case <-r.Context().Done():
		}
	}))
	defer slowServer.Close()

	client := NewClient(ClientOptions{
		Upstreams: config.UpstreamsConfig{
			RecommendationURL: slowServer.URL,
			AIURL:             slowServer.URL,
			DefaultTimeout:    50 * time.Millisecond,
			AITimeout:         500 * time.Millisecond,
		},
		Logger: logger.New("warn", &bytes.Buffer{}),
	})

	t.Run("timeout en servicio estándar responde 503", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/recommendations", nil)
		rec := httptest.NewRecorder()
		client.Forward(rec, req, ForwardOptions{
			Service: ServiceRecommendation,
			Path:    "/internal/recommendations",
		})

		if rec.Code != http.StatusServiceUnavailable {
			t.Fatalf("status = %d, esperaba 503 por timeout", rec.Code)
		}
		code, _ := decodeErrorBody(t, rec.Body.Bytes())
		if code != codeUpstreamUnavailable {
			t.Errorf("code = %q, esperaba %q", code, codeUpstreamUnavailable)
		}
	})

	t.Run("ai-service usa timeout más amplio y responde 200", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodPost, "/api/ai/translate", nil)
		rec := httptest.NewRecorder()
		client.Forward(rec, req, ForwardOptions{
			Service: ServiceAI,
			Path:    "/internal/ai/translate",
			Body:    []byte(`{"text":"Hello","targetLanguage":"es"}`),
		})

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200 con AITimeout", rec.Code)
		}
	})
}

func TestForwardUnreachableUpstreamReturns503WithoutLeakingHost(t *testing.T) {
	closedServer := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) {}))
	closedURL := closedServer.URL
	closedServer.Close()

	client := NewClient(ClientOptions{
		Upstreams: config.UpstreamsConfig{
			CatalogURL:     closedURL,
			DefaultTimeout: time.Second,
		},
		Logger: logger.New("warn", &bytes.Buffer{}),
	})

	req := httptest.NewRequest(http.MethodGet, "/api/movies", nil)
	rec := httptest.NewRecorder()
	client.Forward(rec, req, ForwardOptions{
		Service: ServiceCatalog,
		Path:    "/internal/movies",
	})

	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d, esperaba 503", rec.Code)
	}
	if strings.Contains(rec.Body.String(), "127.0.0.1") {
		t.Fatalf("el body filtró la dirección del upstream: %s", rec.Body.String())
	}
	code, _ := decodeErrorBody(t, rec.Body.Bytes())
	if code != codeUpstreamUnavailable {
		t.Errorf("code = %q, esperaba %q", code, codeUpstreamUnavailable)
	}
}

func TestForwardOversizedResponseReturns503(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(strings.Repeat("a", 256)))
	}))
	defer upstream.Close()

	client := NewClient(ClientOptions{
		Upstreams: config.UpstreamsConfig{
			CatalogURL:     upstream.URL,
			DefaultTimeout: time.Second,
		},
		MaxResponseBytes: 64,
		Logger:           logger.New("error", &bytes.Buffer{}),
	})

	req := httptest.NewRequest(http.MethodGet, "/api/movies", nil)
	rec := httptest.NewRecorder()
	client.Forward(rec, req, ForwardOptions{
		Service: ServiceCatalog,
		Path:    "/internal/movies",
	})

	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d, esperaba 503", rec.Code)
	}
	code, _ := decodeErrorBody(t, rec.Body.Bytes())
	if code != codeUpstreamUnavailable {
		t.Errorf("code = %q, esperaba %q", code, codeUpstreamUnavailable)
	}
}
