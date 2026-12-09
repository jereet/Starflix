package httpapi

import "net/http"

type healthResponse struct {
	Status   string `json:"status"`
	RabbitMQ string `json:"rabbitmq"`
	Ready    bool   `json:"ready"`
}

// handleHealth refleja la salud del proceso (conexión AMQP) y, aparte, si el
// servicio ya acepta interacciones. `ready=false` no degrada el código HTTP.
func (s *Server) handleHealth(w http.ResponseWriter, _ *http.Request) {
	ready := s.ready()
	if s.health != nil && s.health.Healthy() {
		writeJSON(w, http.StatusOK, healthResponse{
			Status:   "ok",
			RabbitMQ: "ok",
			Ready:    ready,
		})
		return
	}

	writeJSON(w, http.StatusServiceUnavailable, healthResponse{
		Status:   "degraded",
		RabbitMQ: "disconnected",
		Ready:    ready,
	})
}
