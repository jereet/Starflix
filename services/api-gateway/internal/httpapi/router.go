package httpapi

import (
	"log/slog"
	"net/http"

	"github.com/go-chi/chi/v5"
)

// RouterDeps agrupa las dependencias necesarias para construir el router HTTP del gateway.
type RouterDeps struct {
	Logger         *slog.Logger
	RabbitMQStatus func() string
}

// NewRouter construye el router chi con middlewares globales, /health y manejo uniforme de errores.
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

	return r
}
