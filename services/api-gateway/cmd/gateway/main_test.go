package main

import (
	"bytes"
	"context"
	"testing"
	"time"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
)

func TestRunStartsAndShutsDownGracefully(t *testing.T) {
	cfg, err := config.LoadFromLookup(func(key string) (string, bool) {
		switch key {
		case "HOST":
			return "127.0.0.1", true
		case "RABBITMQ_URL":
			// Broker inexistente: el suscriptor queda reintentando sin bloquear el arranque.
			return "amqp://guest:guest@127.0.0.1:1/", true
		case "RABBITMQ_RECONNECT_MS":
			return "50", true
		default:
			return "", false
		}
	})
	if err != nil {
		t.Fatalf("config inesperada: %v", err)
	}
	cfg.Server.Port = 0
	cfg.Server.ShutdownTimeout = 2 * time.Second

	var logBuf bytes.Buffer
	log := logger.New("info", &logBuf)

	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() {
		done <- run(ctx, cfg, log)
	}()

	time.Sleep(50 * time.Millisecond)
	cancel()

	select {
	case err := <-done:
		if err != nil {
			t.Fatalf("run() devolvió error al apagar: %v", err)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("timeout esperando graceful shutdown de run()")
	}
}
