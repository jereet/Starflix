package logging

import (
	"log/slog"
	"os"
)

// New builds the structured JSON logger used by the service.
func New(level slog.Level) *slog.Logger {
	return slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{
		Level: level,
	}))
}
