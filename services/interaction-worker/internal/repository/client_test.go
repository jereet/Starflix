package repository

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestUpsertReviewSuccess(t *testing.T) {
	var received graphQLRequest
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			t.Errorf("method = %s, want POST", r.Method)
		}
		if r.URL.Path != "/internal/graphql" {
			t.Errorf("path = %s, want /internal/graphql", r.URL.Path)
		}
		if r.Header.Get("Content-Type") != "application/json" {
			t.Errorf("content type = %q", r.Header.Get("Content-Type"))
		}
		if err := json.NewDecoder(r.Body).Decode(&received); err != nil {
			t.Fatalf("decode request: %v", err)
		}

		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"data":{"upsertReview":{"id":"rev_1","movieId":"507f1f77bcf86cd799439011","userId":"usr_0001","rating":4,"comment":"ok"}}}`))
	}))
	defer server.Close()

	client := New(server.URL, time.Second)
	review, err := client.UpsertReview(context.Background(), UpsertReviewInput{
		MovieID: "507f1f77bcf86cd799439011",
		UserID:  "usr_0001",
		Rating:  4,
		Comment: "ok",
	})
	if err != nil {
		t.Fatalf("UpsertReview() error = %v", err)
	}
	if review.ID != "rev_1" {
		t.Errorf("review.ID = %q", review.ID)
	}
	if !strings.Contains(received.Query, "upsertReview") {
		t.Errorf("query does not contain upsertReview: %s", received.Query)
	}
}

func TestUpsertReviewClassifiesResponses(t *testing.T) {
	tests := []struct {
		name      string
		status    int
		body      string
		permanent bool
	}{
		{
			name:      "bad user input is permanent",
			status:    http.StatusOK,
			body:      `{"errors":[{"message":"invalid rating","extensions":{"code":"BAD_USER_INPUT"}}]}`,
			permanent: true,
		},
		{
			name:      "not found is permanent",
			status:    http.StatusOK,
			body:      `{"errors":[{"message":"movie not found","extensions":{"code":"NOT_FOUND"}}]}`,
			permanent: true,
		},
		{
			name:      "database unavailable is transient",
			status:    http.StatusOK,
			body:      `{"errors":[{"message":"mongo down","extensions":{"code":"DATABASE_UNAVAILABLE"}}]}`,
			permanent: false,
		},
		{
			name:      "unknown graphql code is transient",
			status:    http.StatusOK,
			body:      `{"errors":[{"message":"unexpected"}]}`,
			permanent: false,
		},
		{
			name:      "missing data is transient",
			status:    http.StatusOK,
			body:      `{"data":{"upsertReview":null}}`,
			permanent: false,
		},
		{
			name:      "invalid json is transient",
			status:    http.StatusOK,
			body:      `{not json`,
			permanent: false,
		},
		{
			name:      "server error is transient",
			status:    http.StatusInternalServerError,
			body:      `boom`,
			permanent: false,
		},
		{
			name:      "bad request is permanent",
			status:    http.StatusBadRequest,
			body:      `bad`,
			permanent: true,
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(test.status)
				_, _ = w.Write([]byte(test.body))
			}))
			defer server.Close()

			client := New(server.URL, time.Second)
			_, err := client.UpsertReview(context.Background(), UpsertReviewInput{
				MovieID: "507f1f77bcf86cd799439011",
				UserID:  "usr_0001",
				Rating:  4,
			})
			if err == nil {
				t.Fatal("UpsertReview() error = nil, want error")
			}
			if got := IsPermanent(err); got != test.permanent {
				t.Errorf("IsPermanent() = %v, want %v (err = %v)", got, test.permanent, err)
			}
		})
	}
}

func TestUpsertReviewTimeoutIsTransient(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		time.Sleep(100 * time.Millisecond)
		_, _ = w.Write([]byte(`{"data":{}}`))
	}))
	defer server.Close()

	client := New(server.URL, 10*time.Millisecond)
	_, err := client.UpsertReview(context.Background(), UpsertReviewInput{
		MovieID: "507f1f77bcf86cd799439011",
		UserID:  "usr_0001",
		Rating:  4,
	})
	if err == nil {
		t.Fatal("UpsertReview() error = nil, want timeout")
	}
	if !errors.Is(err, ErrTransient) {
		t.Errorf("error = %v, want ErrTransient", err)
	}
}
