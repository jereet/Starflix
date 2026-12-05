package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/jereet/Starflix/services/interaction-service/internal/config"
	"github.com/jereet/Starflix/services/interaction-service/internal/httpapi"
	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
	"github.com/jereet/Starflix/services/interaction-service/internal/logging"
	"github.com/jereet/Starflix/services/interaction-service/internal/movies"
	"github.com/jereet/Starflix/services/interaction-service/internal/queue"
	"github.com/jereet/Starflix/services/interaction-service/internal/users"
)

func main() {
	cfg, err := config.Load()
	if err != nil {
		fmt.Fprintf(os.Stderr, "configuration error: %v\n", err)
		os.Exit(1)
	}

	logger := logging.New(cfg.LogLevel)
	slog.SetDefault(logger)

	manager := queue.NewManager(cfg.RabbitMQURL, cfg.PublishConfirmTimeout, logger)
	queueCtx, stopQueue := context.WithCancel(context.Background())
	go manager.Run(queueCtx)

	service := interaction.NewService(
		movies.NewCatalogChecker(cfg.CatalogServiceURL, cfg.CatalogTimeout),
		users.NewLocalDirectory(1, 2000),
		manager,
	)

	handler := httpapi.NewHandler(service, manager, logger)
	server := &http.Server{
		Addr:              fmt.Sprintf(":%d", cfg.Port),
		Handler:           handler,
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	go func() {
		logger.Info("http server listening", "port", cfg.Port)
		if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Error("http server failed", "error", err.Error())
			stop()
		}
	}()

	<-ctx.Done()
	logger.Info("shutting down")

	shutdownCtx, cancelShutdown := context.WithTimeout(context.Background(), cfg.ShutdownTimeout)
	defer cancelShutdown()

	if err := server.Shutdown(shutdownCtx); err != nil {
		logger.Error("http shutdown failed", "error", err.Error())
	}

	stopQueue()
	manager.Wait()
	logger.Info("stopped")
}
