package interaction

import (
	"context"
	"errors"
	"testing"
	"time"

	"github.com/jereet/Starflix/services/interaction-service/internal/movies"
)

type stubMovieChecker struct {
	exists bool
	err    error
	calls  int
	lastID string
}

func (s *stubMovieChecker) Exists(_ context.Context, movieID string) (bool, error) {
	s.calls++
	s.lastID = movieID
	return s.exists, s.err
}

type stubUserDirectory struct {
	exists bool
	err    error
	calls  int
	lastID string
}

func (s *stubUserDirectory) Exists(_ context.Context, userID string) (bool, error) {
	s.calls++
	s.lastID = userID
	return s.exists, s.err
}

type stubPublisher struct {
	events []Event
	err    error
}

func (s *stubPublisher) Publish(_ context.Context, event Event) error {
	s.events = append(s.events, event)
	return s.err
}

func TestSubmitSuccess(t *testing.T) {
	movieChecker := &stubMovieChecker{exists: true}
	userDirectory := &stubUserDirectory{exists: true}
	publisher := &stubPublisher{}
	now := time.Date(2026, 12, 3, 12, 34, 56, 789000000, time.UTC)

	service := NewService(
		movieChecker,
		userDirectory,
		publisher,
		WithClock(func() time.Time { return now }),
		WithIDGenerator(func() (string, error) { return "int_test", nil }),
	)

	result, err := service.Submit(context.Background(), Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
		Comment: stringPointer("  Muy buena  "),
	})
	if err != nil {
		t.Fatalf("Submit() error = %v", err)
	}

	if result.InteractionID != "int_test" {
		t.Errorf("InteractionID = %q, want int_test", result.InteractionID)
	}
	if result.QueuedAt != "2026-12-03T12:34:56Z" {
		t.Errorf("QueuedAt = %q", result.QueuedAt)
	}
	if result.Input.Comment == nil || *result.Input.Comment != "Muy buena" {
		t.Errorf("result comment = %v, want trimmed", result.Input.Comment)
	}
	if result.Input.UserID != "usr_0001" || result.Input.MovieID != "507f1f77bcf86cd799439011" || result.Input.Rating != 4 {
		t.Errorf("result input = %+v", result.Input)
	}

	if movieChecker.calls != 1 || movieChecker.lastID != "507f1f77bcf86cd799439011" {
		t.Errorf("movie checker calls = %d, lastID = %q", movieChecker.calls, movieChecker.lastID)
	}
	if userDirectory.calls != 1 || userDirectory.lastID != "usr_0001" {
		t.Errorf("user directory calls = %d, lastID = %q", userDirectory.calls, userDirectory.lastID)
	}
	if len(publisher.events) != 1 {
		t.Fatalf("published events = %d, want 1", len(publisher.events))
	}

	event := publisher.events[0]
	if event.Payload.InteractionID != "int_test" {
		t.Errorf("event interaction id = %q", event.Payload.InteractionID)
	}
	if event.Payload.Comment == nil || *event.Payload.Comment != "Muy buena" {
		t.Errorf("event comment = %v, want trimmed", event.Payload.Comment)
	}
}

func TestSubmitValidationError(t *testing.T) {
	movieChecker := &stubMovieChecker{exists: true}
	userDirectory := &stubUserDirectory{exists: true}
	publisher := &stubPublisher{}

	service := NewService(movieChecker, userDirectory, publisher)
	_, err := service.Submit(context.Background(), Input{
		UserID:  "invalid",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
	})

	var validationErr *ValidationError
	if !errors.As(err, &validationErr) {
		t.Fatalf("Submit() error = %v, want ValidationError", err)
	}
	if validationErr.Code != CodeInvalidUserID {
		t.Errorf("code = %q, want %q", validationErr.Code, CodeInvalidUserID)
	}
	if movieChecker.calls != 0 || userDirectory.calls != 0 || len(publisher.events) != 0 {
		t.Fatal("dependencies were called for an invalid input")
	}
}

func TestSubmitUserNotFound(t *testing.T) {
	movieChecker := &stubMovieChecker{exists: true}
	userDirectory := &stubUserDirectory{exists: false}
	publisher := &stubPublisher{}

	service := NewService(movieChecker, userDirectory, publisher)
	_, err := service.Submit(context.Background(), validInput())

	if !errors.Is(err, ErrUserNotFound) {
		t.Fatalf("Submit() error = %v, want ErrUserNotFound", err)
	}
	if movieChecker.calls != 0 || len(publisher.events) != 0 {
		t.Fatal("movie checker or publisher was called for a missing user")
	}
}

func TestSubmitUserDirectoryError(t *testing.T) {
	movieChecker := &stubMovieChecker{exists: true}
	userDirectory := &stubUserDirectory{err: errors.New("boom")}
	publisher := &stubPublisher{}

	service := NewService(movieChecker, userDirectory, publisher)
	_, err := service.Submit(context.Background(), validInput())

	if !errors.Is(err, ErrCatalogUnavailable) {
		t.Fatalf("Submit() error = %v, want ErrCatalogUnavailable", err)
	}
	if movieChecker.calls != 0 || len(publisher.events) != 0 {
		t.Fatal("movie checker or publisher was called after a user directory error")
	}
}

func TestSubmitMovieNotFound(t *testing.T) {
	movieChecker := &stubMovieChecker{exists: false}
	userDirectory := &stubUserDirectory{exists: true}
	publisher := &stubPublisher{}

	service := NewService(movieChecker, userDirectory, publisher)
	_, err := service.Submit(context.Background(), validInput())

	if !errors.Is(err, ErrMovieNotFound) {
		t.Fatalf("Submit() error = %v, want ErrMovieNotFound", err)
	}
	if len(publisher.events) != 0 {
		t.Fatal("publisher was called for a missing movie")
	}
}

func TestSubmitMovieCheckerError(t *testing.T) {
	movieChecker := &stubMovieChecker{err: errors.New("timeout")}
	userDirectory := &stubUserDirectory{exists: true}
	publisher := &stubPublisher{}

	service := NewService(movieChecker, userDirectory, publisher)
	_, err := service.Submit(context.Background(), validInput())

	if !errors.Is(err, ErrCatalogUnavailable) {
		t.Fatalf("Submit() error = %v, want ErrCatalogUnavailable", err)
	}
	if len(publisher.events) != 0 {
		t.Fatal("publisher was called after a catalog error")
	}
}

func TestSubmitCatalogNotReady(t *testing.T) {
	movieChecker := &stubMovieChecker{err: movies.ErrNotReady}
	userDirectory := &stubUserDirectory{exists: true}
	publisher := &stubPublisher{}

	service := NewService(movieChecker, userDirectory, publisher)
	_, err := service.Submit(context.Background(), validInput())

	if !errors.Is(err, ErrSystemNotReady) {
		t.Fatalf("Submit() error = %v, want ErrSystemNotReady", err)
	}
	if len(publisher.events) != 0 {
		t.Fatal("publisher was called while the catalog was not ready")
	}
}

func TestSubmitPublisherError(t *testing.T) {
	movieChecker := &stubMovieChecker{exists: true}
	userDirectory := &stubUserDirectory{exists: true}
	publisher := &stubPublisher{err: errors.New("queue down")}

	service := NewService(movieChecker, userDirectory, publisher)
	_, err := service.Submit(context.Background(), validInput())

	if !errors.Is(err, ErrQueueUnavailable) {
		t.Fatalf("Submit() error = %v, want ErrQueueUnavailable", err)
	}
	if len(publisher.events) != 1 {
		t.Fatalf("publisher calls = %d, want 1", len(publisher.events))
	}
}

func TestSubmitIDGeneratorError(t *testing.T) {
	movieChecker := &stubMovieChecker{exists: true}
	userDirectory := &stubUserDirectory{exists: true}
	publisher := &stubPublisher{}

	service := NewService(
		movieChecker,
		userDirectory,
		publisher,
		WithIDGenerator(func() (string, error) { return "", errors.New("no random") }),
	)

	if _, err := service.Submit(context.Background(), validInput()); err == nil {
		t.Fatal("Submit() error = nil, want ID generator error")
	} else if errors.Is(err, ErrQueueUnavailable) {
		t.Fatalf("Submit() error = %v, should not be ErrQueueUnavailable", err)
	}
	if len(publisher.events) != 0 {
		t.Fatal("publisher was called after an ID generation error")
	}
}

func TestNewInteractionID(t *testing.T) {
	id, err := newInteractionID()
	if err != nil {
		t.Fatalf("newInteractionID() error = %v", err)
	}
	if len(id) <= len("int_") || id[:4] != "int_" {
		t.Errorf("newInteractionID() = %q, want int_ prefix", id)
	}
}

func validInput() Input {
	return Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
	}
}
