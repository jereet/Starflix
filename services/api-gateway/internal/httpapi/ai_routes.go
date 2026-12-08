package httpapi

import (
	"net/http"
	"net/url"

	"github.com/go-chi/chi/v5"

	"starflix/api-gateway/internal/proxy"
	"starflix/api-gateway/internal/validation"
)

func registerAIRoutes(r chi.Router, fwd Forwarder) {
	r.Post("/ai/translate", func(w http.ResponseWriter, r *http.Request) {
		validBody, err := validation.ValidateTranslateBody(r.Body)
		if err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceAI,
			Method:  http.MethodPost,
			Path:    "/internal/ai/translate",
			Query:   url.Values{},
			Body:    validBody,
		})
	})

	r.Post("/ai/chat", func(w http.ResponseWriter, r *http.Request) {
		validBody, err := validation.ValidateChatBody(r.Body)
		if err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceAI,
			Method:  http.MethodPost,
			Path:    "/internal/ai/chat",
			Query:   url.Values{},
			Body:    validBody,
		})
	})
}
