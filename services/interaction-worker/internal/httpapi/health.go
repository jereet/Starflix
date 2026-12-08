package httpapi

import (
	"encoding/json"
	"log/slog"
	"net/http"
)

// HealthChecker exposes the AMQP consumer readiness.
type HealthChecker interface {
	Healthy() bool
}

type healthResponse struct {
	Status   string `json:"status"`
	RabbitMQ string `json:"rabbitmq"`
}

// NewHandler builds the worker HTTP handler.
func NewHandler(health HealthChecker, _ *slog.Logger) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet {
			w.Header().Set("Allow", http.MethodGet)
			writeJSON(w, http.StatusMethodNotAllowed, map[string]any{
				"error": map[string]string{
					"code":    "METHOD_NOT_ALLOWED",
					"message": "method not allowed",
				},
			})
			return
		}

		if health != nil && health.Healthy() {
			writeJSON(w, http.StatusOK, healthResponse{Status: "ok", RabbitMQ: "ok"})
			return
		}
		writeJSON(w, http.StatusServiceUnavailable, healthResponse{
			Status:   "degraded",
			RabbitMQ: "disconnected",
		})
	})

	return mux
}

func writeJSON(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(payload)
}
