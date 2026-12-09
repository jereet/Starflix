package interaction

import (
	"context"
	"fmt"
)

// Review es la reseña vigente de un usuario sobre una película, tal como la
// devuelve Repository. Los campos opcionales son nil cuando el dato no existe.
type Review struct {
	ID       string
	MovieID  string
	UserID   string
	UserName *string
	Rating   *int
	Comment  string
	Date     *string
	Source   *string
}

// ReviewFinder busca la reseña de un usuario sobre una película.
type ReviewFinder interface {
	FindReview(ctx context.Context, userID, movieID string) (*Review, error)
}

// GetReview valida el formato de los identificadores y devuelve la reseña
// vigente o nil si el usuario no votó la película. No valida existencia.
func (s *Service) GetReview(ctx context.Context, userID, movieID string) (*Review, error) {
	if validationErr := ValidateReviewQuery(userID, movieID); validationErr != nil {
		return nil, validationErr
	}

	review, err := s.reviews.FindReview(ctx, userID, movieID)
	if err != nil {
		return nil, fmt.Errorf("%w: review lookup: %v", ErrRepositoryUnavailable, err)
	}
	return review, nil
}
