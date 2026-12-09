package httpapi

import (
	"net/http"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

// reviewResponse usa los mismos nombres de campo que las reseñas de
// catalog-service (GET /internal/movies/{id}/reviews) y el tipo Review del frontend.
type reviewResponse struct {
	ID       string  `json:"id"`
	MovieID  string  `json:"movieId"`
	UserID   string  `json:"userId"`
	UserName *string `json:"userName"`
	Rating   *int    `json:"rating"`
	Comment  string  `json:"comment"`
	Date     *string `json:"date"`
	Source   *string `json:"source"`
}

type userReviewResponse struct {
	Review *reviewResponse `json:"review"`
}

// handleGetReview resuelve GET /internal/interactions?movieId=...&userId=...
func (s *Server) handleGetReview(w http.ResponseWriter, r *http.Request) {
	if !s.ready() {
		writeSystemNotReady(w)
		return
	}

	query := r.URL.Query()
	review, err := s.service.GetReview(r.Context(), query.Get("userId"), query.Get("movieId"))
	if err != nil {
		s.writeServiceError(w, r, err)
		return
	}

	writeJSON(w, http.StatusOK, userReviewResponse{Review: toReviewResponse(review)})
}

func toReviewResponse(review *interaction.Review) *reviewResponse {
	if review == nil {
		return nil
	}
	return &reviewResponse{
		ID:       review.ID,
		MovieID:  review.MovieID,
		UserID:   review.UserID,
		UserName: review.UserName,
		Rating:   review.Rating,
		Comment:  review.Comment,
		Date:     review.Date,
		Source:   review.Source,
	}
}
