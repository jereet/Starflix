package httpapi

import "net/http"

// HealthResponse representa el contrato JSON de GET /health del API Gateway.
type HealthResponse struct {
	Status   string `json:"status"`
	Service  string `json:"service"`
	RabbitMQ string `json:"rabbitmq"`
}

func healthHandler(rabbitStatus func() string) http.HandlerFunc {
	return func(w http.ResponseWriter, _ *http.Request) {
		rmq := "unknown"
		if rabbitStatus != nil {
			if s := rabbitStatus(); s != "" {
				rmq = s
			}
		}

		WriteJSON(w, http.StatusOK, HealthResponse{
			Status:   "ok",
			Service:  "api-gateway",
			RabbitMQ: rmq,
		})
	}
}
