package users

import (
	"context"
	"strconv"
	"strings"
)

// LocalDirectory is a temporary, in-process user directory.
//
// The real user contract is still owned by catalog-service. Until that
// service exposes a stable lookup endpoint, interaction-service accepts the
// seeded identifiers usr_0001 through usr_2000.
type LocalDirectory struct {
	min int
	max int
}

// NewLocalDirectory builds a directory for the inclusive range [min, max].
func NewLocalDirectory(min, max int) *LocalDirectory {
	return &LocalDirectory{min: min, max: max}
}

// Exists reports whether userID is a well-formed identifier inside the range.
func (d *LocalDirectory) Exists(_ context.Context, userID string) (bool, error) {
	if len(userID) != len("usr_0001") || !strings.HasPrefix(userID, "usr_") {
		return false, nil
	}

	number, err := strconv.Atoi(userID[len("usr_"):])
	if err != nil {
		return false, nil
	}

	return number >= d.min && number <= d.max, nil
}
