package interaction

import (
	"regexp"
	"strings"
	"unicode/utf8"
)

const (
	// MaxCommentLength is the maximum number of runes accepted in a comment.
	MaxCommentLength = 2000
	// MinRating is the lowest accepted rating.
	MinRating = 1
	// MaxRating is the highest accepted rating.
	MaxRating = 5
)

var (
	userIDPattern  = regexp.MustCompile(`^usr_[0-9]{4}$`)
	movieIDPattern = regexp.MustCompile(`^[0-9a-fA-F]{24}$`)
)

// Input is a validated-by-shape interaction request.
type Input struct {
	UserID  string
	MovieID string
	Rating  int
	Comment *string
}

// ValidationError carries the public error code for a malformed interaction.
type ValidationError struct {
	Code    string
	Message string
}

func (e *ValidationError) Error() string {
	return e.Code + ": " + e.Message
}

// Validate checks the domain rules and normalizes the comment.
func Validate(input *Input) *ValidationError {
	if !userIDPattern.MatchString(input.UserID) {
		return &ValidationError{
			Code:    CodeInvalidUserID,
			Message: "user_id must match usr_XXXX",
		}
	}

	if !movieIDPattern.MatchString(input.MovieID) {
		return &ValidationError{
			Code:    CodeInvalidMovieID,
			Message: "movie_id must be a 24-character hexadecimal ObjectId",
		}
	}

	if input.Rating < MinRating || input.Rating > MaxRating {
		return &ValidationError{
			Code:    CodeInvalidRating,
			Message: "rating must be an integer between 1 and 5",
		}
	}

	if input.Comment != nil {
		trimmed := strings.TrimSpace(*input.Comment)
		if trimmed == "" {
			input.Comment = nil
			return nil
		}
		if utf8.RuneCountInString(trimmed) > MaxCommentLength {
			return &ValidationError{
				Code:    CodeInvalidComment,
				Message: "comment must be at most 2000 characters",
			}
		}
		input.Comment = &trimmed
	}

	return nil
}
