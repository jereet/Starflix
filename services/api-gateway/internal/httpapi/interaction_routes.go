package httpapi

import (
	"net/http"
	"net/url"
	"strings"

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

	r.Get("/interactions", func(w http.ResponseWriter, r *http.Request) {
		srcQuery := r.URL.Query()
		movieID := strings.TrimSpace(srcQuery.Get("movieId"))
		userID := strings.TrimSpace(srcQuery.Get("userId"))

		if err := validation.ValidateObjectID(movieID); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}
		if err := validation.ValidateUserID(userID); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceInteraction,
			Path:    "/internal/interactions",
			Query:   url.Values{"movieId": {movieID}, "userId": {userID}},
		})
	})
}
