package httpapi

import (
	"errors"
	"net/http"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

const interactionStatusQueued = "queued"

type interactionResponse struct {
	InteractionID string `json:"interactionId"`
	Status        string `json:"status"`
	MovieID       string `json:"movieId"`
	UserID        string `json:"userId"`
	Rating        int    `json:"rating"`
	Comment       string `json:"comment"`
	QueuedAt      string `json:"queuedAt"`
}

func (s *Server) ready() bool {
	return s.readiness != nil && s.readiness.Ready()
}

func (s *Server) handleInteraction(w http.ResponseWriter, r *http.Request) {
	if !s.ready() {
		writeSystemNotReady(w)
		return
	}

	input, apiErr := decodeInteractionRequest(w, r)
	if apiErr != nil {
		writeAPIError(w, apiErr)
		return
	}

	result, err := s.service.Submit(r.Context(), input)
	if err != nil {
		s.writeServiceError(w, r, err)
		return
	}

	comment := ""
	if result.Input.Comment != nil {
		comment = *result.Input.Comment
	}

	writeJSON(w, http.StatusAccepted, interactionResponse{
		InteractionID: result.InteractionID,
		Status:        interactionStatusQueued,
		MovieID:       result.Input.MovieID,
		UserID:        result.Input.UserID,
		Rating:        result.Input.Rating,
		Comment:       comment,
		QueuedAt:      result.QueuedAt,
	})
}

func (s *Server) writeServiceError(w http.ResponseWriter, r *http.Request, err error) {
	var validationErr *interaction.ValidationError
	if errors.As(err, &validationErr) {
		writeError(w, http.StatusBadRequest, validationErr.Code, validationErr.Message)
		return
	}

	switch {
	case errors.Is(err, interaction.ErrUserNotFound):
		writeError(w, http.StatusBadRequest, "USER_NOT_FOUND", "user not found")
	case errors.Is(err, interaction.ErrMovieNotFound):
		writeError(w, http.StatusNotFound, "MOVIE_NOT_FOUND", "movie not found")
	case errors.Is(err, interaction.ErrRepositoryUnavailable):
		s.log.Warn("repository unavailable",
			"error", err.Error(),
			"request_id", requestIDFromContext(r.Context()),
		)
		writeError(w, http.StatusServiceUnavailable, "REPOSITORY_UNAVAILABLE", "repository unavailable")
	case errors.Is(err, interaction.ErrQueueUnavailable):
		writeError(w, http.StatusServiceUnavailable, "QUEUE_UNAVAILABLE", "interaction could not be queued")
	default:
		s.log.Error("unhandled interaction error",
			"error", err.Error(),
			"request_id", requestIDFromContext(r.Context()),
		)
		writeError(w, http.StatusInternalServerError, "INTERNAL_ERROR", "internal server error")
	}
}
