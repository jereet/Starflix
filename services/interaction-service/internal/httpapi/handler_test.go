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
)

const validBody = `{"user_id":"usr_0001","movie_id":"507f1f77bcf86cd799439011","rating":4,"comment":"Muy buena"}`

type fakeRepository struct {
	refs        interaction.References
	refsErr     error
	refsCalls   int
	review      *interaction.Review
	reviewErr   error
	reviewCalls int
	lastUserID  string
	lastMovieID string
}

func (f *fakeRepository) CheckReferences(_ context.Context, userID, movieID string) (interaction.References, error) {
	f.refsCalls++
	f.lastUserID = userID
	f.lastMovieID = movieID
	return f.refs, f.refsErr
}

func (f *fakeRepository) FindReview(_ context.Context, userID, movieID string) (*interaction.Review, error) {
	f.reviewCalls++
	f.lastUserID = userID
	f.lastMovieID = movieID
	return f.review, f.reviewErr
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

type fakeReadiness struct {
	ready bool
}

func (f fakeReadiness) Ready() bool {
	return f.ready
}

type fixturesOptions struct {
	userExists  bool
	movieExists bool
	refsErr     error
	review      *interaction.Review
	reviewErr   error
	publishErr  error
	healthy     bool
	notReady    bool
}

type fixtures struct {
	handler    http.Handler
	publisher  *fakePublisher
	repository *fakeRepository
}

func newFixtures(opts fixturesOptions) *fixtures {
	repository := &fakeRepository{
		refs: interaction.References{
			UserExists:  opts.userExists,
			MovieExists: opts.movieExists,
		},
		refsErr:   opts.refsErr,
		review:    opts.review,
		reviewErr: opts.reviewErr,
	}
	publisher := &fakePublisher{err: opts.publishErr}

	service := interaction.NewService(
		repository,
		repository,
		publisher,
		interaction.WithClock(func() time.Time {
			return time.Date(2026, 12, 3, 12, 34, 56, 0, time.UTC)
		}),
		interaction.WithIDGenerator(func() (string, error) {
			return "int_test", nil
		}),
	)

	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	handler := NewHandler(service, fakeHealth{healthy: opts.healthy}, fakeReadiness{ready: !opts.notReady}, logger)

	return &fixtures{
		handler:    handler,
		publisher:  publisher,
		repository: repository,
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
	if f.repository.refsCalls != 1 {
		t.Errorf("reference checks = %d, want 1", f.repository.refsCalls)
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

func TestInteractionReferenceErrors(t *testing.T) {
	tests := []struct {
		name        string
		userExists  bool
		movieExists bool
		refsErr     error
		wantStatus  int
		wantCode    string
	}{
		{name: "user not found", userExists: false, movieExists: true, wantStatus: http.StatusBadRequest, wantCode: "USER_NOT_FOUND"},
		{name: "movie not found or quarantined", userExists: true, movieExists: false, wantStatus: http.StatusNotFound, wantCode: "MOVIE_NOT_FOUND"},
		{name: "repository unavailable", refsErr: context.DeadlineExceeded, wantStatus: http.StatusServiceUnavailable, wantCode: "REPOSITORY_UNAVAILABLE"},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			f := newFixtures(fixturesOptions{
				userExists:  test.userExists,
				movieExists: test.movieExists,
				refsErr:     test.refsErr,
				healthy:     true,
			})

			response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
			if response.Code != test.wantStatus {
				t.Fatalf("status = %d, want %d; body=%s", response.Code, test.wantStatus, response.Body.String())
			}
			if code := responseErrorCode(t, response.Body.Bytes()); code != test.wantCode {
				t.Errorf("error code = %q, want %q", code, test.wantCode)
			}
			if len(f.publisher.events) != 0 {
				t.Error("publisher was called")
			}
		})
	}
}

func TestInteractionSystemNotReady(t *testing.T) {
	f := newFixtures(fixturesOptions{
		userExists:  true,
		movieExists: true,
		healthy:     true,
		notReady:    true,
	})

	response := doRequest(t, f.handler, http.MethodPost, "/internal/interactions", "application/json", validBody)
	if response.Code != http.StatusLocked {
		t.Fatalf("status = %d, want 423; body=%s", response.Code, response.Body.String())
	}
	if code := responseErrorCode(t, response.Body.Bytes()); code != "SYSTEM_NOT_READY" {
		t.Errorf("error code = %q, want SYSTEM_NOT_READY", code)
	}
	if got := response.Header().Get("Retry-After"); got != "10" {
		t.Errorf("Retry-After = %q, want 10", got)
	}
	if f.repository.refsCalls != 0 || len(f.publisher.events) != 0 {
		t.Error("repository or publisher was called while not ready")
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
		notReady   bool
		wantStatus int
		wantBody   healthResponse
	}{
		{
			name:       "connected and ready",
			healthy:    true,
			wantStatus: http.StatusOK,
			wantBody:   healthResponse{Status: "ok", RabbitMQ: "ok", Ready: true},
		},
		{
			name:       "connected but not ready stays 200",
			healthy:    true,
			notReady:   true,
			wantStatus: http.StatusOK,
			wantBody:   healthResponse{Status: "ok", RabbitMQ: "ok", Ready: false},
		},
		{
			name:       "disconnected",
			healthy:    false,
			notReady:   true,
			wantStatus: http.StatusServiceUnavailable,
			wantBody:   healthResponse{Status: "degraded", RabbitMQ: "disconnected", Ready: false},
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			f := newFixtures(fixturesOptions{healthy: test.healthy, notReady: test.notReady})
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

const reviewTarget = "/internal/interactions?movieId=507f1f77bcf86cd799439011&userId=usr_0001"

func TestGetReviewFound(t *testing.T) {
	rating := 4
	userName := "Ana"
	date := "2026-12-03T12:34:56Z"
	source := "user"
	f := newFixtures(fixturesOptions{
		healthy: true,
		review: &interaction.Review{
			ID:       "6650f1f77bcf86cd79943901",
			MovieID:  "507f1f77bcf86cd799439011",
			UserID:   "usr_0001",
			UserName: &userName,
			Rating:   &rating,
			Comment:  "Muy buena",
			Date:     &date,
			Source:   &source,
		},
	})

	response := doRequest(t, f.handler, http.MethodGet, reviewTarget, "", "")
	if response.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200; body=%s", response.Code, response.Body.String())
	}

	want := `{"review":{"id":"6650f1f77bcf86cd79943901","movieId":"507f1f77bcf86cd799439011","userId":"usr_0001","userName":"Ana","rating":4,"comment":"Muy buena","date":"2026-12-03T12:34:56Z","source":"user"}}`
	if got := strings.TrimSpace(response.Body.String()); got != want {
		t.Errorf("body = %s\nwant  %s", got, want)
	}
	if f.repository.reviewCalls != 1 || f.repository.lastUserID != "usr_0001" || f.repository.lastMovieID != "507f1f77bcf86cd799439011" {
		t.Errorf("review lookups = %d, user = %q, movie = %q", f.repository.reviewCalls, f.repository.lastUserID, f.repository.lastMovieID)
	}
	if f.repository.refsCalls != 0 {
		t.Error("GET must not validate movie or user existence")
	}
}

func TestGetReviewNullableFields(t *testing.T) {
	f := newFixtures(fixturesOptions{
		healthy: true,
		review: &interaction.Review{
			ID:      "6650f1f77bcf86cd79943901",
			MovieID: "507f1f77bcf86cd799439011",
			UserID:  "usr_0001",
		},
	})

	response := doRequest(t, f.handler, http.MethodGet, reviewTarget, "", "")
	want := `{"review":{"id":"6650f1f77bcf86cd79943901","movieId":"507f1f77bcf86cd799439011","userId":"usr_0001","userName":null,"rating":null,"comment":"","date":null,"source":null}}`
	if got := strings.TrimSpace(response.Body.String()); got != want {
		t.Errorf("body = %s\nwant  %s", got, want)
	}
}

func TestGetReviewMissing(t *testing.T) {
	f := newFixtures(fixturesOptions{healthy: true})

	response := doRequest(t, f.handler, http.MethodGet, reviewTarget, "", "")
	if response.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200; body=%s", response.Code, response.Body.String())
	}
	if got := strings.TrimSpace(response.Body.String()); got != `{"review":null}` {
		t.Errorf("body = %s, want {\"review\":null}", got)
	}
}

func TestGetReviewErrors(t *testing.T) {
	tests := []struct {
		name       string
		target     string
		reviewErr  error
		notReady   bool
		wantStatus int
		wantCode   string
	}{
		{name: "missing user", target: "/internal/interactions?movieId=507f1f77bcf86cd799439011", wantStatus: http.StatusBadRequest, wantCode: "INVALID_USER_ID"},
		{name: "invalid user", target: "/internal/interactions?movieId=507f1f77bcf86cd799439011&userId=usr_1", wantStatus: http.StatusBadRequest, wantCode: "INVALID_USER_ID"},
		{name: "user out of range", target: "/internal/interactions?movieId=507f1f77bcf86cd799439011&userId=usr_2001", wantStatus: http.StatusBadRequest, wantCode: "INVALID_USER_ID"},
		{name: "missing movie", target: "/internal/interactions?userId=usr_0001", wantStatus: http.StatusBadRequest, wantCode: "INVALID_MOVIE_ID"},
		{name: "invalid movie", target: "/internal/interactions?movieId=abc&userId=usr_0001", wantStatus: http.StatusBadRequest, wantCode: "INVALID_MOVIE_ID"},
		{name: "repository unavailable", target: reviewTarget, reviewErr: context.DeadlineExceeded, wantStatus: http.StatusServiceUnavailable, wantCode: "REPOSITORY_UNAVAILABLE"},
		{name: "not ready", target: reviewTarget, notReady: true, wantStatus: http.StatusLocked, wantCode: "SYSTEM_NOT_READY"},
		{name: "not ready wins over invalid ids", target: "/internal/interactions?movieId=abc", notReady: true, wantStatus: http.StatusLocked, wantCode: "SYSTEM_NOT_READY"},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			f := newFixtures(fixturesOptions{healthy: true, reviewErr: test.reviewErr, notReady: test.notReady})

			response := doRequest(t, f.handler, http.MethodGet, test.target, "", "")
			if response.Code != test.wantStatus {
				t.Fatalf("status = %d, want %d; body=%s", response.Code, test.wantStatus, response.Body.String())
			}
			if code := responseErrorCode(t, response.Body.Bytes()); code != test.wantCode {
				t.Errorf("error code = %q, want %q", code, test.wantCode)
			}
			retryAfter := response.Header().Get("Retry-After")
			if test.wantStatus == http.StatusLocked && retryAfter != "10" {
				t.Errorf("Retry-After = %q, want 10", retryAfter)
			}
			if test.wantStatus != http.StatusLocked && retryAfter != "" {
				t.Errorf("unexpected Retry-After = %q", retryAfter)
			}
			if test.notReady && f.repository.reviewCalls != 0 {
				t.Error("repository was called while not ready")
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
			method:     http.MethodDelete,
			target:     "/internal/interactions",
			wantStatus: http.StatusMethodNotAllowed,
			wantCode:   "METHOD_NOT_ALLOWED",
			wantAllow:  "GET, POST",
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
