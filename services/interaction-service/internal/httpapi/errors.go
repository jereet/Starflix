package httpapi

import (
	"encoding/json"
	"net/http"
)

type errorEnvelope struct {
	Error errorDetail `json:"error"`
}

type errorDetail struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

type apiError struct {
	status  int
	code    string
	message string
}

func (e *apiError) Error() string {
	return e.code + ": " + e.message
}

func newAPIError(status int, code, message string) *apiError {
	return &apiError{status: status, code: code, message: message}
}

func invalidBody(message string) *apiError {
	return newAPIError(http.StatusBadRequest, "INVALID_BODY", message)
}

func invalidUserID(message string) *apiError {
	return newAPIError(http.StatusBadRequest, "INVALID_USER_ID", message)
}

func invalidMovieID(message string) *apiError {
	return newAPIError(http.StatusBadRequest, "INVALID_MOVIE_ID", message)
}

func invalidRating(message string) *apiError {
	return newAPIError(http.StatusBadRequest, "INVALID_RATING", message)
}

func invalidComment(message string) *apiError {
	return newAPIError(http.StatusBadRequest, "INVALID_COMMENT", message)
}

func writeAPIError(w http.ResponseWriter, apiErr *apiError) {
	writeError(w, apiErr.status, apiErr.code, apiErr.message)
}

func writeError(w http.ResponseWriter, status int, code, message string) {
	writeJSON(w, status, errorEnvelope{
		Error: errorDetail{
			Code:    code,
			Message: message,
		},
	})
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}
