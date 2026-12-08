package users

import "context"

// Directory answers whether a user identifier exists.
type Directory interface {
	Exists(ctx context.Context, userID string) (bool, error)
}
