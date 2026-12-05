package movies

import "context"

// Checker answers whether a movie exists.
type Checker interface {
	Exists(ctx context.Context, movieID string) (bool, error)
}
