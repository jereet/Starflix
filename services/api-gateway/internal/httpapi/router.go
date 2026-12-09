package httpapi

import (
	"log/slog"
	"net/http"

	"github.com/go-chi/chi/v5"

	"starflix/api-gateway/internal/proxy"
)

// Forwarder abstrae el reenvío de solicitudes HTTP hacia los microservicios internos.
type Forwarder interface {
	Forward(w http.ResponseWriter, r *http.Request, opts proxy.ForwardOptions)
}

// RouterDeps agrupa las dependencias necesarias para construir el router HTTP del gateway.
type RouterDeps struct {
	Logger         *slog.Logger
	Proxy          Forwarder
	RabbitMQStatus func() string
	// Events atiende GET /api/events (stream SSE). Opcional.
	Events http.Handler
}

// NewRouter construye el router chi con middlewares globales, /health, rutas /api/* y manejo uniforme de errores.
func NewRouter(deps RouterDeps) chi.Router {
	r := chi.NewRouter()

	r.Use(RequestIDMiddleware)
	r.Use(RequestLoggerMiddleware(deps.Logger))
	r.Use(RecovererMiddleware(deps.Logger))

	r.NotFound(func(w http.ResponseWriter, _ *http.Request) {
		WriteError(w, http.StatusNotFound, CodeRouteNotFound, "La ruta solicitada no existe.")
	})

	r.MethodNotAllowed(func(w http.ResponseWriter, _ *http.Request) {
		WriteError(w, http.StatusMethodNotAllowed, CodeMethodNotAllowed, "Método HTTP no permitido para esta ruta.")
	})

	r.Get("/health", healthHandler(deps.RabbitMQStatus))

	if deps.Proxy != nil || deps.Events != nil {
		r.Route("/api", func(api chi.Router) {
			if deps.Events != nil {
				api.Method(http.MethodGet, "/events", deps.Events)
			}
			if deps.Proxy != nil {
				registerCatalogRoutes(api, deps.Proxy)
				registerRecommendationRoutes(api, deps.Proxy)
				registerInteractionRoutes(api, deps.Proxy)
				registerAuditRoutes(api, deps.Proxy)
				registerAIRoutes(api, deps.Proxy)
			}
		})
	}

	return r
}
