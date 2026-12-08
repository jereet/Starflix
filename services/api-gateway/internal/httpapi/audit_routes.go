package httpapi

import (
	"net/http"
	"net/url"

	"github.com/go-chi/chi/v5"

	"starflix/api-gateway/internal/proxy"
	"starflix/api-gateway/internal/validation"
)

func registerAuditRoutes(r chi.Router, fwd Forwarder) {
	r.Get("/audit/summary", func(w http.ResponseWriter, r *http.Request) {
		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceCleaning,
			Path:    "/internal/audit/summary",
			Query:   url.Values{},
		})
	})

	r.Get("/audit/entries", func(w http.ResponseWriter, r *http.Request) {
		srcQuery := r.URL.Query()
		if err := validation.ValidatePagination(srcQuery, validation.PaginationOptions{
			AllowPage:  true,
			AllowLimit: true,
		}); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}
		if err := validation.ValidateAuditType(srcQuery.Get("type")); err != nil {
			WriteError(w, http.StatusBadRequest, CodeBadUserInput, err.Error())
			return
		}

		dstQuery := url.Values{}
		copyTrimmedParam(dstQuery, srcQuery, "type")
		copyTrimmedParam(dstQuery, srcQuery, "page")
		copyTrimmedParam(dstQuery, srcQuery, "limit")

		fwd.Forward(w, r, proxy.ForwardOptions{
			Service: proxy.ServiceCleaning,
			Path:    "/internal/audit/entries",
			Query:   dstQuery,
		})
	})
}
