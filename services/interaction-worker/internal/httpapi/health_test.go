package httpapi

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

type fakeHealth struct {
	healthy bool
}

func (f fakeHealth) Healthy() bool {
	return f.healthy
}

func TestHealthEndpoint(t *testing.T) {
	tests := []struct {
		name       string
		healthy    bool
		wantStatus int
		wantState  string
	}{
		{name: "healthy", healthy: true, wantStatus: http.StatusOK, wantState: "ok"},
		{name: "degraded", healthy: false, wantStatus: http.StatusServiceUnavailable, wantState: "disconnected"},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			handler := NewHandler(fakeHealth{healthy: test.healthy}, nil)
			recorder := httptest.NewRecorder()
			handler.ServeHTTP(recorder, httptest.NewRequest(http.MethodGet, "/health", nil))

			if recorder.Code != test.wantStatus {
				t.Fatalf("status = %d, want %d", recorder.Code, test.wantStatus)
			}

			var body healthResponse
			if err := json.Unmarshal(recorder.Body.Bytes(), &body); err != nil {
				t.Fatalf("decode response: %v", err)
			}
			if body.RabbitMQ != test.wantState {
				t.Errorf("rabbitmq = %q, want %q", body.RabbitMQ, test.wantState)
			}
		})
	}
}

func TestHealthEndpointRejectsPost(t *testing.T) {
	handler := NewHandler(fakeHealth{healthy: true}, nil)
	recorder := httptest.NewRecorder()
	handler.ServeHTTP(recorder, httptest.NewRequest(http.MethodPost, "/health", nil))

	if recorder.Code != http.StatusMethodNotAllowed {
		t.Errorf("status = %d, want %d", recorder.Code, http.StatusMethodNotAllowed)
	}
}
