package interaction

import "errors"

// Public validation codes.
const (
	CodeInvalidUserID  = "INVALID_USER_ID"
	CodeInvalidMovieID = "INVALID_MOVIE_ID"
	CodeInvalidRating  = "INVALID_RATING"
	CodeInvalidComment = "INVALID_COMMENT"
)

// Domain errors returned by the service.
var (
	ErrUserNotFound          = errors.New("user not found")
	ErrMovieNotFound         = errors.New("movie not found")
	ErrRepositoryUnavailable = errors.New("repository unavailable")
	ErrQueueUnavailable      = errors.New("queue unavailable")
)
