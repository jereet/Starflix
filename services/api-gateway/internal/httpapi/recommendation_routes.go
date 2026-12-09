package httpapi

import (
	"net/http"
	"net/url"
	"strings"

	"github.com/go-chi/chi/v5"

	"starflix/api-gateway/internal/proxy"
	"starflix/api-gateway/internal/validation"
)

func registerRecommendationRoutes(r chi.Router, fwd Forwarder) {
	r.Get("/recommendations", func(w http.ResponseWriter, r *http.Request) {
		srcQuery := r.URL.Query()
		dstQuery := url.Values{}

		if srcQuery.Has("userId") {
			userID := strings.TrimSpace(srcQuery.Get("userId"))
			if err := validation.ValidateUserID(userID); err != nil {
				WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
				return
			}
			dstQuery.Set("userId", userID)
		}

		if err := validation.ValidatePagination(srcQuery, validation.PaginationOptions{
			AllowPage:  false,
			AllowLimit: true,
		}); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}
		copyTrimmedParam(dstQuery, srcQuery, "limit")

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceRecommendation,
			Path:    "/internal/recommendations",
			Query:   dstQuery,
		})
	})

	r.Get("/movies/{id}/similar", func(w http.ResponseWriter, r *http.Request) {
		id := chi.URLParam(r, "id")
		if err := validation.ValidateObjectID(id); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceRecommendation,
			Path:    "/internal/movies/" + id + "/similar",
			Query:   url.Values{},
		})
	})
}
