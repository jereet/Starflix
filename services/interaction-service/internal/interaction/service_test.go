package interaction

import (
	"context"
	"errors"
	"testing"
	"time"
)

type stubRepository struct {
	refs        References
	refsErr     error
	refsCalls   int
	review      *Review
	reviewErr   error
	reviewCalls int
	lastUserID  string
	lastMovieID string
}

func (s *stubRepository) CheckReferences(_ context.Context, userID, movieID string) (References, error) {
	s.refsCalls++
	s.lastUserID = userID
	s.lastMovieID = movieID
	return s.refs, s.refsErr
}

func (s *stubRepository) FindReview(_ context.Context, userID, movieID string) (*Review, error) {
	s.reviewCalls++
	s.lastUserID = userID
	s.lastMovieID = movieID
	return s.review, s.reviewErr
}

type stubPublisher struct {
	events []Event
	err    error
}

func (s *stubPublisher) Publish(_ context.Context, event Event) error {
	s.events = append(s.events, event)
	return s.err
}

func existingRefs() References {
	return References{UserExists: true, MovieExists: true}
}

func TestSubmitSuccess(t *testing.T) {
	repo := &stubRepository{refs: existingRefs()}
	publisher := &stubPublisher{}
	now := time.Date(2026, 12, 3, 12, 34, 56, 789000000, time.UTC)

	service := NewService(
		repo,
		repo,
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

	if repo.refsCalls != 1 || repo.lastUserID != "usr_0001" || repo.lastMovieID != "507f1f77bcf86cd799439011" {
		t.Errorf("reference calls = %d, user = %q, movie = %q", repo.refsCalls, repo.lastUserID, repo.lastMovieID)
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
	repo := &stubRepository{refs: existingRefs()}
	publisher := &stubPublisher{}

	service := NewService(repo, repo, publisher)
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
	if repo.refsCalls != 0 || len(publisher.events) != 0 {
		t.Fatal("dependencies were called for an invalid input")
	}
}

func TestSubmitReferenceOutcomes(t *testing.T) {
	tests := []struct {
		name    string
		refs    References
		refsErr error
		wantErr error
	}{
		{name: "user not found", refs: References{UserExists: false, MovieExists: true}, wantErr: ErrUserNotFound},
		{name: "user and movie not found", refs: References{}, wantErr: ErrUserNotFound},
		{name: "movie not found", refs: References{UserExists: true, MovieExists: false}, wantErr: ErrMovieNotFound},
		{name: "repository error", refsErr: errors.New("timeout"), wantErr: ErrRepositoryUnavailable},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			repo := &stubRepository{refs: test.refs, refsErr: test.refsErr}
			publisher := &stubPublisher{}

			service := NewService(repo, repo, publisher)
			_, err := service.Submit(context.Background(), validInput())

			if !errors.Is(err, test.wantErr) {
				t.Fatalf("Submit() error = %v, want %v", err, test.wantErr)
			}
			if len(publisher.events) != 0 {
				t.Fatal("publisher was called")
			}
		})
	}
}

func TestSubmitPublisherError(t *testing.T) {
	repo := &stubRepository{refs: existingRefs()}
	publisher := &stubPublisher{err: errors.New("queue down")}

	service := NewService(repo, repo, publisher)
	_, err := service.Submit(context.Background(), validInput())

	if !errors.Is(err, ErrQueueUnavailable) {
		t.Fatalf("Submit() error = %v, want ErrQueueUnavailable", err)
	}
	if len(publisher.events) != 1 {
		t.Fatalf("publisher calls = %d, want 1", len(publisher.events))
	}
}

func TestSubmitIDGeneratorError(t *testing.T) {
	repo := &stubRepository{refs: existingRefs()}
	publisher := &stubPublisher{}

	service := NewService(
		repo,
		repo,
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

func TestGetReviewFound(t *testing.T) {
	rating := 5
	repo := &stubRepository{review: &Review{ID: "r1", MovieID: "507f1f77bcf86cd799439011", UserID: "usr_0001", Rating: &rating}}
	service := NewService(repo, repo, &stubPublisher{})

	review, err := service.GetReview(context.Background(), "usr_0001", "507f1f77bcf86cd799439011")
	if err != nil {
		t.Fatalf("GetReview() error = %v", err)
	}
	if review == nil || review.ID != "r1" || *review.Rating != 5 {
		t.Fatalf("review = %+v", review)
	}
	if repo.reviewCalls != 1 || repo.lastUserID != "usr_0001" || repo.lastMovieID != "507f1f77bcf86cd799439011" {
		t.Errorf("review calls = %d, user = %q, movie = %q", repo.reviewCalls, repo.lastUserID, repo.lastMovieID)
	}
	if repo.refsCalls != 0 {
		t.Error("GetReview must not check movie or user existence")
	}
}

func TestGetReviewMissing(t *testing.T) {
	repo := &stubRepository{}
	service := NewService(repo, repo, &stubPublisher{})

	review, err := service.GetReview(context.Background(), "usr_0001", "507f1f77bcf86cd799439011")
	if err != nil || review != nil {
		t.Fatalf("GetReview() = %+v, %v; want nil, nil", review, err)
	}
}

func TestGetReviewValidationAndErrors(t *testing.T) {
	tests := []struct {
		name      string
		userID    string
		movieID   string
		reviewErr error
		wantCode  string
		wantErr   error
	}{
		{name: "invalid user", userID: "user_1", movieID: "507f1f77bcf86cd799439011", wantCode: CodeInvalidUserID},
		{name: "missing user", userID: "", movieID: "507f1f77bcf86cd799439011", wantCode: CodeInvalidUserID},
		{name: "user below range", userID: "usr_0000", movieID: "507f1f77bcf86cd799439011", wantCode: CodeInvalidUserID},
		{name: "user above range", userID: "usr_2001", movieID: "507f1f77bcf86cd799439011", wantCode: CodeInvalidUserID},
		{name: "invalid movie", userID: "usr_0001", movieID: "abc", wantCode: CodeInvalidMovieID},
		{name: "repository error", userID: "usr_0001", movieID: "507f1f77bcf86cd799439011", reviewErr: errors.New("down"), wantErr: ErrRepositoryUnavailable},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			repo := &stubRepository{reviewErr: test.reviewErr}
			service := NewService(repo, repo, &stubPublisher{})

			_, err := service.GetReview(context.Background(), test.userID, test.movieID)
			if test.wantCode != "" {
				var validationErr *ValidationError
				if !errors.As(err, &validationErr) || validationErr.Code != test.wantCode {
					t.Fatalf("GetReview() error = %v, want code %s", err, test.wantCode)
				}
				if repo.reviewCalls != 0 {
					t.Error("repository called for invalid identifiers")
				}
				return
			}
			if !errors.Is(err, test.wantErr) {
				t.Fatalf("GetReview() error = %v, want %v", err, test.wantErr)
			}
		})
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
