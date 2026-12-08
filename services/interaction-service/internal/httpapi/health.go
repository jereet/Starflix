package httpapi

import "net/http"

type healthResponse struct {
	Status   string `json:"status"`
	RabbitMQ string `json:"rabbitmq"`
}

func (s *Server) handleHealth(w http.ResponseWriter, _ *http.Request) {
	if s.health != nil && s.health.Healthy() {
		writeJSON(w, http.StatusOK, healthResponse{
			Status:   "ok",
			RabbitMQ: "ok",
		})
		return
	}

	writeJSON(w, http.StatusServiceUnavailable, healthResponse{
		Status:   "degraded",
		RabbitMQ: "disconnected",
	})
}
