package interaction

import (
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/google/uuid"

	"github.com/jereet/Starflix/services/interaction-service/internal/movies"
	"github.com/jereet/Starflix/services/interaction-service/internal/users"
)

// Publisher queues a validated interaction event.
type Publisher interface {
	Publish(ctx context.Context, event Event) error
}

// Result is the successful submission response.
type Result struct {
	InteractionID string
	QueuedAt      string
	Input         Input
}

// Service orchestrates validation, existence checks and publication.
type Service struct {
	movies    movies.Checker
	users     users.Directory
	publisher Publisher
	now       func() time.Time
	newID     func() (string, error)
}

// Option customizes optional service dependencies.
type Option func(*Service)

// WithClock overrides the time source, mostly for tests.
func WithClock(now func() time.Time) Option {
	return func(s *Service) {
		s.now = now
	}
}

// WithIDGenerator overrides the interaction ID generator, mostly for tests.
func WithIDGenerator(newID func() (string, error)) Option {
	return func(s *Service) {
		s.newID = newID
	}
}

// NewService wires the interaction use case.
func NewService(movieChecker movies.Checker, userDirectory users.Directory, publisher Publisher, opts ...Option) *Service {
	service := &Service{
		movies:    movieChecker,
		users:     userDirectory,
		publisher: publisher,
		now:       time.Now,
		newID:     newInteractionID,
	}
	for _, opt := range opts {
		opt(service)
	}
	return service
}

// Submit validates and queues one interaction.
func (s *Service) Submit(ctx context.Context, input Input) (Result, error) {
	if validationErr := Validate(&input); validationErr != nil {
		return Result{}, validationErr
	}

	userExists, err := s.users.Exists(ctx, input.UserID)
	if err != nil {
		return Result{}, fmt.Errorf("%w: user directory: %v", ErrCatalogUnavailable, err)
	}
	if !userExists {
		return Result{}, ErrUserNotFound
	}

	movieExists, err := s.movies.Exists(ctx, input.MovieID)
	if errors.Is(err, movies.ErrNotReady) {
		return Result{}, ErrSystemNotReady
	}
	if err != nil {
		return Result{}, fmt.Errorf("%w: movie catalog: %v", ErrCatalogUnavailable, err)
	}
	if !movieExists {
		return Result{}, ErrMovieNotFound
	}

	interactionID, err := s.newID()
	if err != nil {
		return Result{}, fmt.Errorf("generate interaction id: %w", err)
	}

	event := NewEvent(input, interactionID, s.now())
	if err := s.publisher.Publish(ctx, event); err != nil {
		return Result{}, fmt.Errorf("%w: %v", ErrQueueUnavailable, err)
	}

	return Result{
		InteractionID: interactionID,
		QueuedAt:      event.OccurredAt,
		Input:         input,
	}, nil
}

func newInteractionID() (string, error) {
	id, err := uuid.NewV7()
	if err != nil {
		return "", err
	}
	return "int_" + id.String(), nil
}
