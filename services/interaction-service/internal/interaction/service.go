package interaction

import (
	"context"
	"fmt"
	"time"

	"github.com/google/uuid"
)

// Publisher queues a validated interaction event.
type Publisher interface {
	Publish(ctx context.Context, event Event) error
}

// References reports whether the user and the movie of an interaction exist.
type References struct {
	UserExists  bool
	MovieExists bool
}

// ReferenceChecker verifies the existence of the user and the movie in Repository.
type ReferenceChecker interface {
	CheckReferences(ctx context.Context, userID, movieID string) (References, error)
}

// Result is the successful submission response.
type Result struct {
	InteractionID string
	QueuedAt      string
	Input         Input
}

// Service orchestrates validation, existence checks and publication.
type Service struct {
	references ReferenceChecker
	reviews    ReviewFinder
	publisher  Publisher
	now        func() time.Time
	newID      func() (string, error)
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
func NewService(references ReferenceChecker, reviews ReviewFinder, publisher Publisher, opts ...Option) *Service {
	service := &Service{
		references: references,
		reviews:    reviews,
		publisher:  publisher,
		now:        time.Now,
		newID:      newInteractionID,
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

	refs, err := s.references.CheckReferences(ctx, input.UserID, input.MovieID)
	if err != nil {
		return Result{}, fmt.Errorf("%w: reference check: %v", ErrRepositoryUnavailable, err)
	}
	if !refs.UserExists {
		return Result{}, ErrUserNotFound
	}
	if !refs.MovieExists {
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
