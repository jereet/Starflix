package httpapi

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"starflix/api-gateway/internal/logger"
)

func TestHealthEndpoint(t *testing.T) {
	tests := []struct {
		name         string
		statusFn     func() string
		wantRabbitMQ string
	}{
		{
			name:         "modo mock",
			statusFn:     func() string { return "mock" },
			wantRabbitMQ: "mock",
		},
		{
			name:         "conectado a rabbitmq",
			statusFn:     func() string { return "connected" },
			wantRabbitMQ: "connected",
		},
		{
			name:         "reconectando a rabbitmq",
			statusFn:     func() string { return "reconnecting" },
			wantRabbitMQ: "reconnecting",
		},
		{
			name:         "sin proveedor de estado",
			statusFn:     nil,
			wantRabbitMQ: "unknown",
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			var logBuf bytes.Buffer
			r := NewRouter(RouterDeps{
				Logger:         logger.New("info", &logBuf),
				RabbitMQStatus: tc.statusFn,
			})

			req := httptest.NewRequest(http.MethodGet, "/health", nil)
			rec := httptest.NewRecorder()
			r.ServeHTTP(rec, req)

			if rec.Code != http.StatusOK {
				t.Fatalf("status = %d, esperaba %d", rec.Code, http.StatusOK)
			}
			if ct := rec.Header().Get("Content-Type"); !strings.HasPrefix(ct, "application/json") {
				t.Errorf("Content-Type = %q, esperaba application/json", ct)
			}
			if rec.Header().Get(HeaderRequestID) == "" {
				t.Errorf("esperaba header %s generado automáticamente", HeaderRequestID)
			}

			var body HealthResponse
			if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
				t.Fatalf("JSON inválido en /health: %v", err)
			}
			if body.Status != "ok" || body.Service != "api-gateway" || body.RabbitMQ != tc.wantRabbitMQ {
				t.Errorf("body = %+v, esperaba status=ok service=api-gateway rabbitmq=%q", body, tc.wantRabbitMQ)
			}
		})
	}
}

func TestRequestIDPropagationAndSanitization(t *testing.T) {
	var logBuf bytes.Buffer
	r := NewRouter(RouterDeps{
		Logger:         logger.New("debug", &logBuf),
		RabbitMQStatus: func() string { return "mock" },
	})

	var capturedCtxID string
	r.Get("/api/ping", func(w http.ResponseWriter, r *http.Request) {
		capturedCtxID = RequestIDFromContext(r.Context())
		WriteJSON(w, http.StatusOK, map[string]string{"pong": "ok"})
	})

	t.Run("preserva X-Request-Id entrante válido", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/ping", nil)
		req.Header.Set(HeaderRequestID, "req-frontend-12345")
		rec := httptest.NewRecorder()
		r.ServeHTTP(rec, req)

		if got := rec.Header().Get(HeaderRequestID); got != "req-frontend-12345" {
			t.Errorf("response %s = %q, esperaba %q", HeaderRequestID, got, "req-frontend-12345")
		}
		if capturedCtxID != "req-frontend-12345" {
			t.Errorf("context request_id = %q, esperaba %q", capturedCtxID, "req-frontend-12345")
		}
	})

	t.Run("reemplaza X-Request-Id inválido con espacios o muy largo", func(t *testing.T) {
		invalidID := "bad id\twith spaces"
		req := httptest.NewRequest(http.MethodGet, "/api/ping", nil)
		req.Header.Set(HeaderRequestID, invalidID)
		rec := httptest.NewRecorder()
		r.ServeHTTP(rec, req)

		got := rec.Header().Get(HeaderRequestID)
		if got == "" || got == invalidID {
			t.Errorf("esperaba un nuevo %s generado, obtuvo %q", HeaderRequestID, got)
		}
	})
}

func TestNotFoundReturnsUniformJSON(t *testing.T) {
	var logBuf bytes.Buffer
	r := NewRouter(RouterDeps{
		Logger:         logger.New("info", &logBuf),
		RabbitMQStatus: func() string { return "mock" },
	})

	req := httptest.NewRequest(http.MethodGet, "/api/no-existe", nil)
	rec := httptest.NewRecorder()
	r.ServeHTTP(rec, req)

	if rec.Code != http.StatusNotFound {
		t.Fatalf("status = %d, esperaba %d", rec.Code, http.StatusNotFound)
	}
	if ct := rec.Header().Get("Content-Type"); !strings.HasPrefix(ct, "application/json") {
		t.Errorf("Content-Type = %q, esperaba application/json", ct)
	}

	var body ErrorResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("error al parsear JSON 404: %v (raw: %s)", err, rec.Body.String())
	}
	if body.Error.Code != CodeRouteNotFound {
		t.Errorf("error.code = %q, esperaba %q", body.Error.Code, CodeRouteNotFound)
	}
	if body.Error.Message == "" {
		t.Error("error.message no debería estar vacío")
	}
}

func TestMethodNotAllowedReturnsUniformJSON(t *testing.T) {
	var logBuf bytes.Buffer
	r := NewRouter(RouterDeps{
		Logger:         logger.New("info", &logBuf),
		RabbitMQStatus: func() string { return "mock" },
	})

	req := httptest.NewRequest(http.MethodPost, "/health", nil)
	rec := httptest.NewRecorder()
	r.ServeHTTP(rec, req)

	if rec.Code != http.StatusMethodNotAllowed {
		t.Fatalf("status = %d, esperaba %d", rec.Code, http.StatusMethodNotAllowed)
	}

	var body ErrorResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("error al parsear JSON 405: %v", err)
	}
	if body.Error.Code != CodeMethodNotAllowed {
		t.Errorf("error.code = %q, esperaba %q", body.Error.Code, CodeMethodNotAllowed)
	}
}

func TestRecovererReturnsUniformInternalErrorWithoutLeakingDetails(t *testing.T) {
	var logBuf bytes.Buffer
	r := NewRouter(RouterDeps{
		Logger:         logger.New("info", &logBuf),
		RabbitMQStatus: func() string { return "mock" },
	})

	r.Get("/api/boom", func(http.ResponseWriter, *http.Request) {
		panic("credencial-secreta-interna")
	})

	req := httptest.NewRequest(http.MethodGet, "/api/boom", nil)
	req.Header.Set(HeaderRequestID, "req-panic-01")
	rec := httptest.NewRecorder()
	r.ServeHTTP(rec, req)

	if rec.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d, esperaba %d", rec.Code, http.StatusInternalServerError)
	}
	if strings.Contains(rec.Body.String(), "credencial-secreta-interna") {
		t.Fatal("el body HTTP filtró detalles internos del panic")
	}

	var body ErrorResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("error al parsear JSON 500: %v", err)
	}
	if body.Error.Code != CodeInternalError {
		t.Errorf("error.code = %q, esperaba %q", body.Error.Code, CodeInternalError)
	}

	logged := logBuf.String()
	if !strings.Contains(logged, "credencial-secreta-interna") || !strings.Contains(logged, "req-panic-01") {
		t.Errorf("esperaba panic y request_id en el log interno, obtuvo: %s", logged)
	}
}

func TestWriteJSONFallbackOnEncodeFailure(t *testing.T) {
	rec := httptest.NewRecorder()
	WriteJSON(rec, http.StatusOK, map[string]any{"bad": make(chan int)})

	if rec.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d, esperaba %d", rec.Code, http.StatusInternalServerError)
	}
	var body ErrorResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("fallback JSON inválido: %v", err)
	}
	if body.Error.Code != CodeInternalError {
		t.Errorf("error.code = %q, esperaba %q", body.Error.Code, CodeInternalError)
	}
}
