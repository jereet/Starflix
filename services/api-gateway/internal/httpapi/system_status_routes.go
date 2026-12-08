package httpapi

import (
	"net/http"

	"github.com/go-chi/chi/v5"

	"starflix/api-gateway/internal/state"
)

func registerSystemStatusRoute(r chi.Router, statusFn func() state.SystemStatus) {
	r.Get("/system/status", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		WriteJSON(w, http.StatusOK, statusFn())
	})
}
