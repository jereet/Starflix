package queue

import (
	"context"
	"errors"
	"io"
	"log/slog"
	"testing"
	"time"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

func testLogger() *slog.Logger {
	return slog.New(slog.NewTextHandler(io.Discard, nil))
}

func TestPublishBeforeConnection(t *testing.T) {
	manager := NewManager("amqp://guest:guest@localhost:5672/", time.Second, testLogger())

	err := manager.Publish(context.Background(), interaction.NewEvent(interaction.Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
	}, "int_test", time.Now()))

	if !errors.Is(err, ErrUnavailable) {
		t.Fatalf("Publish() error = %v, want ErrUnavailable", err)
	}
}

func TestNextBackoff(t *testing.T) {
	tests := []struct {
		current time.Duration
		want    time.Duration
	}{
		{current: time.Second, want: 2 * time.Second},
		{current: 10 * time.Second, want: 20 * time.Second},
		{current: 20 * time.Second, want: maxBackoff},
		{current: maxBackoff, want: maxBackoff},
	}

	for _, test := range tests {
		if got := nextBackoff(test.current); got != test.want {
			t.Errorf("nextBackoff(%v) = %v, want %v", test.current, got, test.want)
		}
	}
}
