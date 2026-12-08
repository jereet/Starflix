package movies

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strings"
	"time"
)

// ErrUnavailable marks a catalog lookup that could not be answered.
var ErrUnavailable = errors.New("movie catalog unavailable")

// ErrNotReady marks a catalog lookup answered while curation is still pending.
var ErrNotReady = errors.New("movie catalog curation in progress")

const (
	// CurationStatusHeader signals whether catalog data is already curated.
	CurationStatusHeader = "X-Curation-Status"
	// CurationStatusPending is the header value while curation is in progress.
	CurationStatusPending = "pending"
)

// CatalogChecker verifies movie existence against catalog-service.
type CatalogChecker struct {
	baseURL string
	client  *http.Client
}

var _ Checker = (*CatalogChecker)(nil)

// NewCatalogChecker builds a checker for the given catalog base URL.
func NewCatalogChecker(baseURL string, timeout time.Duration) *CatalogChecker {
	return &CatalogChecker{
		baseURL: strings.TrimRight(baseURL, "/"),
		client: &http.Client{
			Timeout: timeout,
		},
	}
}

// Exists performs GET /internal/movies/{id}.
func (c *CatalogChecker) Exists(ctx context.Context, movieID string) (bool, error) {
	endpoint := c.baseURL + "/internal/movies/" + url.PathEscape(movieID)

	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return false, fmt.Errorf("%w: build request: %v", ErrUnavailable, err)
	}

	resp, err := c.client.Do(req)
	if err != nil {
		return false, fmt.Errorf("%w: request failed: %v", ErrUnavailable, err)
	}
	defer resp.Body.Close()

	if status := strings.TrimSpace(resp.Header.Get(CurationStatusHeader)); status != "" && !strings.EqualFold(status, "done") {
		return false, ErrNotReady
	}

	// Drain a bounded amount so keep-alive connections can be reused.
	_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 1<<20))

	switch resp.StatusCode {
	case http.StatusOK:
		return true, nil
	case http.StatusNotFound:
		return false, nil
	default:
		return false, fmt.Errorf("%w: unexpected status %d", ErrUnavailable, resp.StatusCode)
	}
}
