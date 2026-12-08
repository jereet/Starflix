package httpapi

import (
	"context"
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
	"github.com/jereet/Starflix/services/interaction-service/internal/movies"
	"github.com/jereet/Starflix/services/interaction-service/internal/users"
)

const validBody = `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":4,"comment":"Muy buena"}`

type fakeMovieChecker struct {
	exists bool
	err    error
	calls  int
	lastID string
}

func (f *fakeMovieChecker) Exists(_ context.Context, movieID string) (bool, error) {
	f.calls++
	f.lastID = movieID
	return f.exists, f.err
}

type fakeUserDirectory struct {
	exists bool
	err    error
	calls  int
	lastID string
}

func (f *fakeUserDirectory) Exists(_ context.Context, userID string) (bool, error) {
	f.calls++
	f.lastID = userID
	return f.exists, f.err
}

type fakePublisher struct {
	events []interaction.Event
	err    error
}

func (f *fakePublisher) Publish(_ context.Context, event interaction.Event) error {
	f.events = append(f.events, event)
	return f.err
}

type fakeHealth struct {
	healthy bool
}

func (f fakeHealth) Healthy() bool {
	return f.healthy
}

type fixturesOptions struct {
	userExists  bool
	userErr     error
	movieExists bool
	movieErr    error
	publishErr  error
	healthy     bool
	directory   users.Directory
}

type fixtures struct {
	handler       http.Handler
	publisher     *fakePublisher
	movieChecker  *fakeMovieChecker
	userDirectory *fakeUserDirectory
}

func newFixtures(opts fixturesOptions) *fixtures {
	movieChecker := &fakeMovieChecker{
		exists: opts.movieExists,
		err:    opts.movieErr,
	}

	userDirectory := &fakeUserDirectory{
		exists: opts.userExists,
		err:    opts.userErr,
	}

	var directory users.Directory = userDirectory
	if opts.directory != nil {
		directory = opts.directory
	}

	publisher := &fakePublisher{err: opts.publishErr}
	service := interaction.NewService(
		movieChecker,
		directory,
		publisher,
		interaction.WithClock(func() time.Time {
			return time.Date(2026, 12, 3, 12, 34, 56, 0, time.UTC)
		}),
		interaction.WithIDGenerator(func() (string, error) {
			return "int_test", nil
		}),
	)

	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	handler := NewHandler(service, fakeHealth{healthy: opts.healthy}, logger)

	return &fixtures{
		handler:       handler,
		publisher:     publisher,
		movieChecker:  movieChecker,
		userDirectory: userDirectory,
	}
}

func doRequest(t *testing.T, handler http.Handler, method, target, contentType, body string) *httptest.ResponseRecorder {
	t.Helper()

	request := httptest.NewRequest(method, target, strings.NewReader(body))
	if contentType != "" {
		request.Header.Set("Content-Type", contentType)
	}

	recorder := httptest.NewRecorder()
	handler.ServeHTTP(recorder, request)
	return recorder
}

func responseErrorCode(t *testing.T, body []byte) string {
	t.Helper()

	var envelope errorEnvelope
	if err := json.Unmarshal(body, &envelope); err != nil {
		t.Fatalf("decode error response: %v; body=%s", err, body)
	}
	return envelope.Error.Code
}

func TestInteractionAccepted(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists:  true,
		movieExists: true,
		healthy:     true,
	})

	// Cuerpo idéntico al que produce validation.ValidateInteractionBody en api-gateway.
	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
	if response.Code != http.StatusAccepted {
		t.Fatalf("status = %d, want 202; body=%s", response.Code, response.Body.String())
	}

	var body interactionResponse
	if err := json.Unmarshal(response.Body.Bytes(), &body); err != nil {
		t.Fatalf("decode response: %v", err)
	}
	want := interactionResponse{
		InteractionID: "int_test",
		Status:        "queued",
		MovieID:       "507f1f77bcf86cd799439011",
		UserID:        "usr_0001",
		Rating:        4,
		Comment:       "Muy buena",
		QueuedAt:      "2026-12-03T12:34:56Z",
	}
	if body != want {
		t.Errorf("body = %+v, want %+v", body, want)
	}
	if got := response.Header().Get("Content-Type"); got != "application/json" {
		t.Errorf("Content-Type = %q, want application/json", got)
	}
	if response.Header().Get(requestIDHeader) == "" {
		t.Error("missing X-Request-ID response header")
	}

	if len(f.publisher.events) != 1 {
		t.Fatalf("published events = %d, want 1", len(f.publisher.events))
	}
	event := f.publisher.events[0]
	if event.Payload.UserID != "usr_0001" || event.Payload.MovieID != "507f1f77bcf86cd799439011" {
		t.Errorf("unexpected payload: %+v", event.Payload)
	}
	if event.Payload.Comment == nil || *event.Payload.Comment != "Muy buena" {
		t.Errorf("comment = %v, want trimmed", event.Payload.Comment)
	}
	if event.OccurredAt != body.QueuedAt {
		t.Errorf("queuedAt = %q, event occurredAt = %q", body.QueuedAt, event.OccurredAt)
	}
	if f.movieChecker.calls != 1 || f.userDirectory.calls != 1 {
		t.Errorf("dependency calls = movie:%d user:%d, want 1 each", f.movieChecker.calls, f.userDirectory.calls)
	}
}

func TestInteractionAcceptedWithoutComment(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists:  true,
		movieExists: true,
		healthy:     true,
	})

	body := `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":3}`
	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", body)
	if response.Code != http.StatusAccepted {
		t.Fatalf("status = %d, want 202; body=%s", response.Code, response.Body.String())
	}

	var receipt interactionResponse
	if err := json.Unmarshal(response.Body.Bytes(), &receipt); err != nil {
		t.Fatalf("decode response: %v", err)
	}
	if receipt.Comment != "" {
		t.Errorf("comment = %q, want empty string", receipt.Comment)
	}
	if receipt.Rating != 3 || receipt.Status != "queued" {
		t.Errorf("receipt = %+v", receipt)
	}
}

func TestInteractionRejectsCamelCaseAliases(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists:  true,
		movieExists: true,
		healthy:     true,
	})

	body := `{"userId":"usr_0001","movieId":"507f1f77bcf86cd799439011","rating":4}`
	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", body)
	if response.Code != http.StatusBadRequest {
		t.Fatalf("status = %d, want 400; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "INVALID_BODY" {
		t.Errorf("error code = %q, want INVALID_BODY", code)
	}
	if len(f.publisher.events) != 0 {
		t.Error("publisher was called for a camelCase request")
	}
}

func TestInteractionValidationErrors(t *testing.T) {
	longComment := strings.Repeat("a", interaction.MaxCommentLength+1)

	tests := []struct {
		name        string
		contentType string
		body        string
		wantCode    string
	}{
		{
			name:        "malformed json",
			contentType: "application/json",
			body:        `{"user_id":`,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "top-level null",
			contentType: "application/json",
			body:        `null`,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "top-level array",
			contentType: "application/json",
			body:        `[]`,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "top-level scalar",
			contentType: "application/json",
			body:        `"usr_0001"`,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "unknown field",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":4,"extra":1}`,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "trailing content",
			contentType: "application/json",
			body:        validBody + `{}`,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "missing content type",
			contentType: "",
			body:        validBody,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "wrong content type",
			contentType: "text/plain",
			body:        validBody,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "body too large",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":4,"comment":"` + strings.Repeat("a", int(maxBodyBytes)) + `"}`,
			wantCode:    "INVALID_BODY",
		},
		{
			name:        "missing user",
			contentType: "application/json",
			body:        `{"movie_id":"507f1f77bcf86cd799439011","rating":4}`,
			wantCode:    "INVALID_USER_ID",
		},
		{
			name:        "null user treated as missing",
			contentType: "application/json",
			body:        `{"user_id":null,"movie_id":"507f1f77bcf86cd799439011","rating":4}`,
			wantCode:    "INVALID_USER_ID",
		},
		{
			name:        "invalid user format",
			contentType: "application/json",
			body:        `{"user_id":"usr_1","movie_id":"507f1f77bcf86cd799439011","rating":4}`,
			wantCode:    "INVALID_USER_ID",
		},
		{
			name:        "user wrong type",
			contentType: "application/json",
			body:        `{"user_id":1,"movie_id":"507f1f77bcf86cd799439011","rating":4}`,
			wantCode:    "INVALID_USER_ID",
		},
		{
			name:        "missing movie",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","rating":4}`,
			wantCode:    "INVALID_MOVIE_ID",
		},
		{
			name:        "invalid movie format",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"abc","rating":4}`,
			wantCode:    "INVALID_MOVIE_ID",
		},
		{
			name:        "movie wrong type",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":1,"rating":4}`,
			wantCode:    "INVALID_MOVIE_ID",
		},
		{
			name:        "missing rating",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011"}`,
			wantCode:    "INVALID_RATING",
		},
		{
			name:        "rating zero",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":0}`,
			wantCode:    "INVALID_RATING",
		},
		{
			name:        "rating six",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":6}`,
			wantCode:    "INVALID_RATING",
		},
		{
			name:        "rating string",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":"4"}`,
			wantCode:    "INVALID_RATING",
		},
		{
			name:        "rating decimal",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":4.5}`,
			wantCode:    "INVALID_RATING",
		},
		{
			name:        "rating boolean",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":true}`,
			wantCode:    "INVALID_RATING",
		},
		{
			name:        "rating null",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":null}`,
			wantCode:    "INVALID_RATING",
		},
		{
			name:        "comment wrong type",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":4,"comment":5}`,
			wantCode:    "INVALID_COMMENT",
		},
		{
			name:        "comment too long",
			contentType: "application/json",
			body:        `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":4,"comment":"` + longComment + `"}`,
			wantCode:    "INVALID_COMMENT",
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			f := newFixtures(fixturesOptions{
				userExists:  true,
				movieExists: true,
				healthy:     true,
			})

			response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", test.contentType, test.body)
			if response.Code != http.StatusBadRequest {
				t.Fatalf("status = %d, want 400; body=%s", response.Code, response.Body.String())
			}
			if code := responseErrorCode(t, response.Body.Bytes()); code != test.wantCode {
				t.Errorf("error code = %q, want %q", code, test.wantCode)
			}
			if len(f.publisher.events) != 0 {
				t.Error("publisher was called for an invalid request")
			}
		})
	}
}

func TestInteractionUserNotFound(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists:  false,
		movieExists: true,
		healthy:     true,
	})

	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
	if response.Code != http.StatusBadRequest {
		t.Fatalf("status = %d, want 400; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "USER_NOT_FOUND" {
		t.Errorf("error code = %q, want USER_NOT_FOUND", code)
	}
	if f.movieChecker.calls != 0 || len(f.publisher.events) != 0 {
		t.Error("movie checker or publisher was called for a missing user")
	}
}

func TestInteractionLocalUserOutOfRange(t *testing.T) {
	f := newFixtures(fixturesOptions{
		movieExists: true,
		healthy:     true,
		directory:   users.NewLocalDirectory(1, 2000),
	})

	body := `{"user_id":"usr_2001","movie_id":"507f1f77bcf86cd799439011","rating":4}`
	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", body)
	if response.Code != http.StatusBadRequest {
		t.Fatalf("status = %d, want 400; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "USER_NOT_FOUND" {
		t.Errorf("error code = %q, want USER_NOT_FOUND", code)
	}
	if f.movieChecker.calls != 0 || len(f.publisher.events) != 0 {
		t.Error("movie checker or publisher was called for an out-of-range user")
	}
}

func TestInteractionUserDirectoryUnavailable(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userErr:     context.DeadlineExceeded,
		movieExists: true,
		healthy:     true,
	})

	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
	if response.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d, want 503; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "CATALOG_UNAVAILABLE" {
		t.Errorf("error code = %q, want CATALOG_UNAVAILABLE", code)
	}
}

func TestInteractionMovieNotFound(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists:  true,
		movieExists: false,
		healthy:     true,
	})

	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
	if response.Code != http.StatusNotFound {
		t.Fatalf("status = %d, want 404; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "MOVIE_NOT_FOUND" {
		t.Errorf("error code = %q, want MOVIE_NOT_FOUND", code)
	}
	if len(f.publisher.events) != 0 {
		t.Error("publisher was called for a missing movie")
	}
}

func TestInteractionSystemNotReady(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists: true,
		movieErr:   movies.ErrNotReady,
		healthy:    true,
	})

	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
	if response.Code != http.StatusLocked {
		t.Fatalf("status = %d, want 423; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "SYSTEM_NOT_READY" {
		t.Errorf("error code = %q, want SYSTEM_NOT_READY", code)
	}
	if len(f.publisher.events) != 0 {
		t.Error("publisher was called while the catalog was not ready")
	}
}

func TestInteractionMovieUnavailable(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists: true,
		movieErr:   context.DeadlineExceeded,
		healthy:    true,
	})

	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
	if response.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d, want 503; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "CATALOG_UNAVAILABLE" {
		t.Errorf("error code = %q, want CATALOG_UNAVAILABLE", code)
	}
	if len(f.publisher.events) != 0 {
		t.Error("publisher was called after a catalog error")
	}
}

func TestInteractionQueueUnavailable(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists:  true,
		movieExists: true,
		publishErr:  context.DeadlineExceeded,
		healthy:     true,
	})

	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
	if response.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d, want 503; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "QUEUE_UNAVAILABLE" {
		t.Errorf("error code = %q, want QUEUE_UNAVAILABLE", code)
	}
	if len(f.publisher.events) != 1 {
		t.Errorf("publisher calls = %d, want 1", len(f.publisher.events))
	}
}

func TestHealth(t *testing.T) {
	tests := []struct {
		name       string
		healthy    bool
		wantStatus int
		wantBody   healthResponse
	}{
		{
			name:       "connected",
			healthy:    true,
			wantStatus: http.StatusOK,
			wantBody:   healthResponse{Status: "ok", RabbitMQ: "ok"},
		},
		{
			name:       "disconnected",
			healthy:    false,
			wantStatus: http.StatusServiceUnavailable,
			wantBody:   healthResponse{Status: "degraded", RabbitMQ: "disconnected"},
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			f := newFixtures(fixturesOptions{healthy: test.healthy})
			response := doRequest(t, f.handler, http.MethodGet, "/health", "", "")

			if response.Code != test.wantStatus {
				t.Fatalf("status = %d, want %d", response.Code, test.wantStatus)
			}

			var body healthResponse
			if err := json.Unmarshal(response.Body.Bytes(), &body); err != nil {
				t.Fatalf("decode health response: %v", err)
			}
			if body != test.wantBody {
				t.Errorf("body = %+v, want %+v", body, test.wantBody)
			}
		})
	}
}

func TestRouting(t *testing.T) {
	f := newFixtures(fixturesOptions{healthy: true})

	tests := []struct {
		name       string
		method     string
		target     string
		wantStatus int
		wantCode   string
		wantAllow  string
	}{
		{
			name:       "wrong interactions method",
			method:     http.MethodGet,
			target:     "/internal/interactions",
			wantStatus: http.StatusMethodNotAllowed,
			wantCode:   "METHOD_NOT_ALLOWED",
			wantAllow:  http.MethodPost,
		},
		{
			name:       "wrong health method",
			method:     http.MethodPost,
			target:     "/health",
			wantStatus: http.StatusMethodNotAllowed,
			wantCode:   "METHOD_NOT_ALLOWED",
			wantAllow:  http.MethodGet,
		},
		{
			name:       "unknown route",
			method:     http.MethodGet,
			target:     "/unknown",
			wantStatus: http.StatusNotFound,
			wantCode:   "NOT_FOUND",
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			response := doRequest(t, f.handler, test.method, test.target, "", "")
			if response.Code != test.wantStatus {
				t.Fatalf("status = %d, want %d", response.Code, test.wantStatus)
			}
			if code := responseErrorCode(t, response.Body.Bytes()); code != test.wantCode {
				t.Errorf("error code = %q, want %q", code, test.wantCode)
			}
			if test.wantAllow != "" && response.Header().Get("Allow") != test.wantAllow {
				t.Errorf("Allow = %q, want %q", response.Header().Get("Allow"), test.wantAllow)
			}
		})
	}
}

func TestRequestIDEcho(t *testing.T) {
	f := newFixtures(fixturesOptions{healthy: true})

	request := httptest.NewRequest(http.MethodGet, "/health", nil)
	request.Header.Set(requestIDHeader, "request-123")
	recorder := httptest.NewRecorder()
	f.handler.ServeHTTP(recorder, request)

	if got := recorder.Header().Get(requestIDHeader); got != "request-123" {
		t.Errorf("X-Request-ID = %q, want request-123", got)
	}
}
