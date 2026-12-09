package httpapi

import (
	"log/slog"
	"net/http"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

// HealthChecker exposes the AMQP readiness of the service.
type HealthChecker interface {
	Healthy() bool
}

// ReadinessChecker exposes whether the service already accepts interactions.
type ReadinessChecker interface {
	Ready() bool
}

// Server contains the HTTP handlers.
type Server struct {
	service   *interaction.Service
	health    HealthChecker
	readiness ReadinessChecker
	log       *slog.Logger
}

// NewHandler builds the full HTTP handler with middleware.
func NewHandler(service *interaction.Service, health HealthChecker, readiness ReadinessChecker, log *slog.Logger) http.Handler {
	if log == nil {
		log = slog.Default()
	}

	server := &Server{
		service:   service,
		health:    health,
		readiness: readiness,
		log:       log,
	}

	var handler http.Handler = http.HandlerFunc(server.route)
	handler = recoverMiddleware(log, handler)
	handler = loggingMiddleware(log, handler)
	handler = requestIDMiddleware(handler)
	return handler
}

func (s *Server) route(w http.ResponseWriter, r *http.Request) {
	switch r.URL.Path {
	case "/health":
		if r.Method != http.MethodGet {
			methodNotAllowed(w, http.MethodGet)
			return
		}
		s.handleHealth(w, r)
	case "/internal/interactions":
		switch r.Method {
		case http.MethodPost:
			s.handleInteraction(w, r)
		case http.MethodGet:
			s.handleGetReview(w, r)
		default:
			methodNotAllowed(w, http.MethodGet+", "+http.MethodPost)
		}
	default:
		writeError(w, http.StatusNotFound, "NOT_FOUND", "resource not found")
	}
}

func methodNotAllowed(w http.ResponseWriter, allowed string) {
	w.Header().Set("Allow", allowed)
	writeError(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "method not allowed")
}
