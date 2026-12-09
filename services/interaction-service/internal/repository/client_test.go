package repository

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

type capturedRequest struct {
	Query     string            `json:"query"`
	Variables map[string]string `json:"variables"`
}

func newServer(t *testing.T, status int, body string, captured *capturedRequest) *httptest.Server {
	t.Helper()
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || r.URL.Path != "/internal/graphql" {
			t.Errorf("request = %s %s, want POST /internal/graphql", r.Method, r.URL.Path)
		}
		if got := r.Header.Get("Content-Type"); got != "application/json" {
			t.Errorf("Content-Type = %q", got)
		}
		raw, _ := io.ReadAll(r.Body)
		if captured != nil {
			if err := json.Unmarshal(raw, captured); err != nil {
				t.Errorf("decode request: %v", err)
			}
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(status)
		_, _ = io.WriteString(w, body)
	}))
	t.Cleanup(server.Close)
	return server
}

func TestCheckReferences(t *testing.T) {
	tests := []struct {
		name      string
		body      string
		wantUser  bool
		wantMovie bool
	}{
		{name: "both exist", body: `{"data":{"user":{"id":"usr_0001"},"movie":{"id":"507f1f77bcf86cd799439011"}}}`, wantUser: true, wantMovie: true},
		{name: "user missing", body: `{"data":{"user":null,"movie":{"id":"507f1f77bcf86cd799439011"}}}`, wantMovie: true},
		{name: "movie missing or quarantined", body: `{"data":{"user":{"id":"usr_0001"},"movie":null}}`, wantUser: true},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			var captured capturedRequest
			server := newServer(t, http.StatusOK, test.body, &captured)
			client := New(server.URL+"/", time.Second)

			refs, err := client.CheckReferences(context.Background(), "usr_0001", "507f1f77bcf86cd799439011")
			if err != nil {
				t.Fatalf("CheckReferences() error = %v", err)
			}
			if refs.UserExists != test.wantUser || refs.MovieExists != test.wantMovie {
				t.Errorf("refs = %+v", refs)
			}
			if !strings.Contains(captured.Query, "user(id: $userId)") || !strings.Contains(captured.Query, "movie(id: $movieId)") {
				t.Errorf("query = %s", captured.Query)
			}
			if captured.Variables["userId"] != "usr_0001" || captured.Variables["movieId"] != "507f1f77bcf86cd799439011" {
				t.Errorf("variables = %v", captured.Variables)
			}
		})
	}
}

func TestFindReview(t *testing.T) {
	var captured capturedRequest
	server := newServer(t, http.StatusOK, `{"data":{"review":{"id":"r1","movieId":"507f1f77bcf86cd799439011","userId":"usr_0001","userName":"Ana","rating":4,"comment":"Muy buena","date":"2026-12-03T12:34:56Z","source":"user"}}}`, &captured)
	client := New(server.URL, time.Second)

	review, err := client.FindReview(context.Background(), "usr_0001", "507f1f77bcf86cd799439011")
	if err != nil {
		t.Fatalf("FindReview() error = %v", err)
	}
	if review == nil {
		t.Fatal("review = nil")
	}
	if review.ID != "r1" || review.UserID != "usr_0001" || review.Comment != "Muy buena" {
		t.Errorf("review = %+v", review)
	}
	if review.Rating == nil || *review.Rating != 4 || review.UserName == nil || *review.UserName != "Ana" {
		t.Errorf("optional fields = rating:%v userName:%v", review.Rating, review.UserName)
	}
	if review.Date == nil || *review.Date != "2026-12-03T12:34:56Z" || review.Source == nil || *review.Source != "user" {
		t.Errorf("optional fields = date:%v source:%v", review.Date, review.Source)
	}
	if !strings.Contains(captured.Query, "review(userId: $userId, movieId: $movieId)") {
		t.Errorf("query = %s", captured.Query)
	}
}

func TestFindReviewNull(t *testing.T) {
	server := newServer(t, http.StatusOK, `{"data":{"review":null}}`, nil)
	client := New(server.URL, time.Second)

	review, err := client.FindReview(context.Background(), "usr_0001", "507f1f77bcf86cd799439011")
	if err != nil || review != nil {
		t.Fatalf("FindReview() = %+v, %v; want nil, nil", review, err)
	}
}

func TestFindReviewNullableFields(t *testing.T) {
	server := newServer(t, http.StatusOK, `{"data":{"review":{"id":"r1","movieId":"m","userId":"usr_0001","userName":null,"rating":null,"comment":"","date":null,"source":null}}}`, nil)
	client := New(server.URL, time.Second)

	review, err := client.FindReview(context.Background(), "usr_0001", "507f1f77bcf86cd799439011")
	if err != nil {
		t.Fatalf("FindReview() error = %v", err)
	}
	if review.Rating != nil || review.UserName != nil || review.Date != nil || review.Source != nil {
		t.Errorf("review = %+v, want nil optional fields", review)
	}
}

func TestCurationStatus(t *testing.T) {
	var captured capturedRequest
	server := newServer(t, http.StatusOK, `{"data":{"systemState":{"curation":{"status":"done"}}}}`, &captured)
	client := New(server.URL, time.Second)

	status, err := client.CurationStatus(context.Background())
	if err != nil {
		t.Fatalf("CurationStatus() error = %v", err)
	}
	if status != "done" {
		t.Errorf("status = %q, want done", status)
	}
	if !strings.Contains(captured.Query, "systemState { curation { status } }") {
		t.Errorf("query = %s", captured.Query)
	}
}

func TestQueryErrorsAreUnavailable(t *testing.T) {
	tests := []struct {
		name   string
		status int
		body   string
	}{
		{name: "http 500", status: http.StatusInternalServerError, body: `{"error":"boom"}`},
		{name: "http 400", status: http.StatusBadRequest, body: `{}`},
		{name: "graphql error", status: http.StatusOK, body: `{"data":null,"errors":[{"message":"sin conexión","extensions":{"code":"DATABASE_UNAVAILABLE"}}]}`},
		{name: "invalid json", status: http.StatusOK, body: `not json`},
		{name: "no data", status: http.StatusOK, body: `{}`},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			server := newServer(t, test.status, test.body, nil)
			client := New(server.URL, time.Second)

			if _, err := client.CheckReferences(context.Background(), "usr_0001", "507f1f77bcf86cd799439011"); !errors.Is(err, ErrUnavailable) {
				t.Errorf("CheckReferences() error = %v, want ErrUnavailable", err)
			}
			if _, err := client.FindReview(context.Background(), "usr_0001", "507f1f77bcf86cd799439011"); !errors.Is(err, ErrUnavailable) {
				t.Errorf("FindReview() error = %v, want ErrUnavailable", err)
			}
			if _, err := client.CurationStatus(context.Background()); !errors.Is(err, ErrUnavailable) {
				t.Errorf("CurationStatus() error = %v, want ErrUnavailable", err)
			}
		})
	}
}

func TestCurationStatusMissingField(t *testing.T) {
	server := newServer(t, http.StatusOK, `{"data":{"systemState":null}}`, nil)
	client := New(server.URL, time.Second)

	if _, err := client.CurationStatus(context.Background()); !errors.Is(err, ErrUnavailable) {
		t.Errorf("CurationStatus() error = %v, want ErrUnavailable", err)
	}
}

func TestTimeout(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-r.Context().Done():
		case <-time.After(time.Second):
		}
	}))
	defer server.Close()
	client := New(server.URL, 20*time.Millisecond)

	if _, err := client.CheckReferences(context.Background(), "usr_0001", "507f1f77bcf86cd799439011"); !errors.Is(err, ErrUnavailable) {
		t.Errorf("CheckReferences() error = %v, want ErrUnavailable", err)
	}
}

func TestUnreachable(t *testing.T) {
	server := httptest.NewServer(http.NotFoundHandler())
	url := server.URL
	server.Close()
	client := New(url, time.Second)

	if _, err := client.CurationStatus(context.Background()); !errors.Is(err, ErrUnavailable) {
		t.Errorf("CurationStatus() error = %v, want ErrUnavailable", err)
	}
}
