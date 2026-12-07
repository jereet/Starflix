package httpapi

import (
	"errors"
	"net/http"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

type interactionResponse struct {
	InteractionID string `json:"interactionId"`
}

func (s *Server) handleInteraction(w http.ResponseWriter, r *http.Request) {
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

	writeJSON(w, http.StatusAccepted, interactionResponse{
		InteractionID: result.InteractionID,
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
	case errors.Is(err, interaction.ErrSystemNotReady):
		writeError(w, http.StatusLocked, "SYSTEM_NOT_READY", "catalog not ready")
	case errors.Is(err, interaction.ErrCatalogUnavailable):
		writeError(w, http.StatusServiceUnavailable, "CATALOG_UNAVAILABLE", "catalog service unavailable")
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
