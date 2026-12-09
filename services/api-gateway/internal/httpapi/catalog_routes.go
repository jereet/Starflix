package httpapi

import (
	"net/http"
	"net/url"
	"strings"

	"github.com/go-chi/chi/v5"

	"starflix/api-gateway/internal/proxy"
	"starflix/api-gateway/internal/validation"
)

func registerCatalogRoutes(r chi.Router, fwd Forwarder) {
	r.Get("/movies", func(w http.ResponseWriter, r *http.Request) {
		srcQuery := r.URL.Query()
		if err := validation.ValidatePagination(srcQuery, validation.PaginationOptions{
			AllowPage:  true,
			AllowLimit: true,
		}); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		dstQuery := url.Values{}
		copyTrimmedParam(dstQuery, srcQuery, "page")
		copyTrimmedParam(dstQuery, srcQuery, "limit")
		copyTrimmedParam(dstQuery, srcQuery, "q")
		copyMultiTrimmedParam(dstQuery, srcQuery, "genre")

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceCatalog,
			Path:    "/internal/movies",
			Query:   dstQuery,
		})
	})

	r.Get("/movies/{id}", func(w http.ResponseWriter, r *http.Request) {
		id := chi.URLParam(r, "id")
		if err := validation.ValidateObjectID(id); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceCatalog,
			Path:    "/internal/movies/" + id,
			Query:   url.Values{},
		})
	})

	r.Get("/movies/{id}/reviews", func(w http.ResponseWriter, r *http.Request) {
		id := chi.URLParam(r, "id")
		if err := validation.ValidateObjectID(id); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		srcQuery := r.URL.Query()
		if err := validation.ValidatePagination(srcQuery, validation.PaginationOptions{
			AllowPage:  true,
			AllowLimit: true,
		}); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		dstQuery := url.Values{}
		copyTrimmedParam(dstQuery, srcQuery, "page")
		copyTrimmedParam(dstQuery, srcQuery, "limit")

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceCatalog,
			Path:    "/internal/movies/" + id + "/reviews",
			Query:   dstQuery,
		})
	})

	r.Get("/users", func(w http.ResponseWriter, r *http.Request) {
		srcQuery := r.URL.Query()
		if err := validation.ValidatePagination(srcQuery, validation.PaginationOptions{
			AllowPage:  false,
			AllowLimit: true,
		}); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		dstQuery := url.Values{}
		copyTrimmedParam(dstQuery, srcQuery, "q")
		copyTrimmedParam(dstQuery, srcQuery, "limit")

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceCatalog,
			Path:    "/internal/users",
			Query:   dstQuery,
		})
	})

	r.Get("/users/{userId}/reviews", func(w http.ResponseWriter, r *http.Request) {
		userID := chi.URLParam(r, "userId")
		if err := validation.ValidateUserID(userID); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		srcQuery := r.URL.Query()
		if err := validation.ValidateMinRating(srcQuery); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}
		if err := validation.ValidatePagination(srcQuery, validation.PaginationOptions{
			AllowPage:  false,
			AllowLimit: true,
		}); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		dstQuery := url.Values{}
		copyTrimmedParam(dstQuery, srcQuery, "minRating")
		copyTrimmedParam(dstQuery, srcQuery, "limit")

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceCatalog,
			Path:    "/internal/users/" + userID + "/reviews",
			Query:   dstQuery,
		})
	})
}

func copyTrimmedParam(dst, src url.Values, key string) {
	if !src.Has(key) {
		return
	}
	if v := strings.TrimSpace(src.Get(key)); v != "" {
		dst.Set(key, v)
	}
}

func copyMultiTrimmedParam(dst, src url.Values, key string) {
	for _, raw := range src[key] {
		if v := strings.TrimSpace(raw); v != "" {
			dst.Add(key, v)
		}
	}
}
