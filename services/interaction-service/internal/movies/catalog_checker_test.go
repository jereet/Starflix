package movies

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestCatalogCheckerExists(t *testing.T) {
	tests := []struct {
		name       string
		status     int
		wantExists bool
		wantErr    bool
	}{
		{name: "exists", status: http.StatusOK, wantExists: true},
		{name: "not found", status: http.StatusNotFound, wantExists: false},
		{name: "server error", status: http.StatusInternalServerError, wantErr: true},
		{name: "bad request", status: http.StatusBadRequest, wantErr: true},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(test.status)
			}))
			defer server.Close()

			checker := NewCatalogChecker(server.URL+"/", time.Second)
			exists, err := checker.Exists(context.Background(), "507f1f77bcf86cd799439011")

			if test.wantErr {
				if !errors.Is(err, ErrUnavailable) {
					t.Fatalf("Exists() error = %v, want ErrUnavailable", err)
				}
				return
			}
			if err != nil {
				t.Fatalf("Exists() error = %v", err)
			}
			if exists != test.wantExists {
				t.Errorf("Exists() = %v, want %v", exists, test.wantExists)
			}
		})
	}
}

func TestCatalogCheckerNotReady(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set(CurationStatusHeader, CurationStatusPending)
		w.WriteHeader(http.StatusOK)
	}))
	defer server.Close()

	checker := NewCatalogChecker(server.URL, time.Second)
	_, err := checker.Exists(context.Background(), "507f1f77bcf86cd799439011")

	if !errors.Is(err, ErrNotReady) {
		t.Fatalf("Exists() error = %v, want ErrNotReady", err)
	}
}

func TestCatalogCheckerEscapesMovieID(t *testing.T) {
	var gotPath string
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		gotPath = r.URL.EscapedPath()
		w.WriteHeader(http.StatusOK)
	}))
	defer server.Close()

	checker := NewCatalogChecker(server.URL, time.Second)
	if _, err := checker.Exists(context.Background(), "abc/def"); err != nil {
		t.Fatalf("Exists() error = %v", err)
	}

	want := "/internal/movies/abc%2Fdef"
	if gotPath != want {
		t.Errorf("path = %q, want %q", gotPath, want)
	}
}

func TestCatalogCheckerTimeout(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(_ http.ResponseWriter, r *http.Request) {
		<-r.Context().Done()
	}))
	defer server.Close()

	checker := NewCatalogChecker(server.URL, 20*time.Millisecond)
	_, err := checker.Exists(context.Background(), "507f1f77bcf86cd799439011")

	if !errors.Is(err, ErrUnavailable) {
		t.Fatalf("Exists() error = %v, want ErrUnavailable", err)
	}
}
