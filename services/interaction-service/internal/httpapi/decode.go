package httpapi

import (
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
	"strings"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

const maxBodyBytes int64 = 1 << 20

type rawInteractionRequest struct {
	UserID  *string `json:"user_id"`
	MovieID *string `json:"movie_id"`
	Rating  *int    `json:"rating"`
	Comment *string `json:"comment"`
}

func decodeInteractionRequest(w http.ResponseWriter, r *http.Request) (interaction.Input, *apiError) {
	if r.ContentLength > maxBodyBytes {
		return interaction.Input{}, invalidBody("request body exceeds 1 MiB")
	}

	mediaType, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || !strings.EqualFold(mediaType, "application/json") {
		return interaction.Input{}, invalidBody("Content-Type must be application/json")
	}

	r.Body = http.MaxBytesReader(w, r.Body, maxBodyBytes)

	decoder := json.NewDecoder(r.Body)
	decoder.DisallowUnknownFields()

	var raw *rawInteractionRequest
	if err := decoder.Decode(&raw); err != nil {
		return interaction.Input{}, decodeError(err)
	}

	var extra json.RawMessage
	if err := decoder.Decode(&extra); err != io.EOF {
		return interaction.Input{}, invalidBody("request body must contain a single JSON object")
	}

	if raw == nil {
		return interaction.Input{}, invalidBody("request body must be a JSON object")
	}

	if raw.UserID == nil {
		return interaction.Input{}, invalidUserID("user_id is required")
	}
	if raw.MovieID == nil {
		return interaction.Input{}, invalidMovieID("movie_id is required")
	}
	if raw.Rating == nil {
		return interaction.Input{}, invalidRating("rating is required")
	}

	input := interaction.Input{
		UserID:  *raw.UserID,
		MovieID: *raw.MovieID,
		Rating:  *raw.Rating,
		Comment: raw.Comment,
	}

	return input, nil
}

func decodeError(err error) *apiError {
	var maxBytesErr *http.MaxBytesError
	if errors.As(err, &maxBytesErr) {
		return invalidBody("request body exceeds 1 MiB")
	}

	var typeErr *json.UnmarshalTypeError
	if errors.As(err, &typeErr) {
		switch typeErr.Field {
		case "user_id":
			return invalidUserID("user_id must be a string")
		case "movie_id":
			return invalidMovieID("movie_id must be a string")
		case "rating":
			return invalidRating("rating must be an integer between 1 and 5")
		case "comment":
			return invalidComment("comment must be a string or null")
		}
	}

	return invalidBody("request body must be valid JSON with known fields")
}
