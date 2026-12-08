package users

import (
	"context"
	"testing"
)

func TestLocalDirectoryExists(t *testing.T) {
	directory := NewLocalDirectory(1, 2000)

	tests := []struct {
		name   string
		userID string
		want   bool
	}{
		{name: "first user", userID: "usr_0001", want: true},
		{name: "last user", userID: "usr_2000", want: true},
		{name: "zero", userID: "usr_0000", want: false},
		{name: "above range", userID: "usr_2001", want: false},
		{name: "far above range", userID: "usr_9999", want: false},
		{name: "letters", userID: "usr_abcd", want: false},
		{name: "short", userID: "usr_1", want: false},
		{name: "empty", userID: "", want: false},
		{name: "wrong prefix", userID: "user_0001", want: false},
		{name: "suffix", userID: "usr_0001x", want: false},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			got, err := directory.Exists(context.Background(), test.userID)
			if err != nil {
				t.Fatalf("Exists() error = %v", err)
			}
			if got != test.want {
				t.Errorf("Exists(%q) = %v, want %v", test.userID, got, test.want)
			}
		})
	}
}
