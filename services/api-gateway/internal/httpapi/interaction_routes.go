package httpapi

import (
	"net/http"
	"net/url"

	"github.com/go-chi/chi/v5"

	"starflix/api-gateway/internal/proxy"
	"starflix/api-gateway/internal/validation"
)

func registerInteractionRoutes(r chi.Router, fwd Forwarder) {
	r.Post("/interactions", func(w http.ResponseWriter, r *http.Request) {
		normalizedBody, err := validation.ValidateInteractionBody(r.Body)
		if err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceInteraction,
			Method:  http.MethodPost,
			Path:    "/internal/interactions",
			Query:   url.Values{},
			Body:    normalizedBody,
		})
	})
}
