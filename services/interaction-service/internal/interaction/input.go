package interaction

import (
	"regexp"
	"strconv"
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
	// MinUserNumber and MaxUserNumber bound the fixed identity set usr_0001..usr_2000.
	MinUserNumber = 1
	MaxUserNumber = 2000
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
	if err := validateIdentifiers(input.UserID, input.MovieID, "user_id", "movie_id"); err != nil {
		return err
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

// ValidateReviewQuery checks only the format of the identifiers used by the
// review lookup (query params userId and movieId). The usr_0001..usr_2000
// range is part of the identity format in the public contract, so it is
// checked locally without asking Repository.
func ValidateReviewQuery(userID, movieID string) *ValidationError {
	if err := validateIdentifiers(userID, movieID, "userId", "movieId"); err != nil {
		return err
	}
	if number, _ := strconv.Atoi(userID[len("usr_"):]); number < MinUserNumber || number > MaxUserNumber {
		return &ValidationError{
			Code:    CodeInvalidUserID,
			Message: "userId must be between usr_0001 and usr_2000",
		}
	}
	return nil
}

func validateIdentifiers(userID, movieID, userField, movieField string) *ValidationError {
	if !userIDPattern.MatchString(userID) {
		return &ValidationError{
			Code:    CodeInvalidUserID,
			Message: userField + " must match usr_XXXX",
		}
	}

	if !movieIDPattern.MatchString(movieID) {
		return &ValidationError{
			Code:    CodeInvalidMovieID,
			Message: movieField + " must be a 24-character hexadecimal ObjectId",
		}
	}
	return nil
}
