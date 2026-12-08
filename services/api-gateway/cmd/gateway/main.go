package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"sync"
	"syscall"
	"time"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/httpapi"
	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/messaging"
	"starflix/api-gateway/internal/proxy"
	"starflix/api-gateway/internal/state"
)

func main() {
	cfg, err := config.Load()
	if err != nil {
		fallbackLog := logger.New("error", os.Stderr)
		fallbackLog.Error("configuración inválida al iniciar api-gateway", "error", err.Error())
		os.Exit(1)
	}

	log := logger.New(cfg.Server.LogLevel, os.Stdout)

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	if err := run(ctx, cfg, log); err != nil {
		log.Error("api-gateway finalizó con error", "error", err.Error())
		os.Exit(1)
	}
}

func run(ctx context.Context, cfg config.Config, log *slog.Logger) error {
	statusStore := state.NewStore()

	var subscriber messaging.Subscriber
	if cfg.RabbitMQ.Mode == config.RabbitMQModeMock {
		subscriber = messaging.NewMockSubscriber(statusStore, log)
	} else {
		subscriber = messaging.NewAMQPSubscriber(cfg.RabbitMQ, statusStore, log)
	}

	subCtx, cancelSub := context.WithCancel(ctx)
	var subWG sync.WaitGroup
	subWG.Add(1)
	go func() {
		defer subWG.Done()
		subscriber.Start(subCtx)
	}()
	defer func() {
		cancelSub()
		subWG.Wait()
	}()

	proxyClient := proxy.NewClient(proxy.ClientOptions{
		Upstreams: cfg.Upstreams,
		Logger:    log,
		Observer:  statusStore.ObserveUpstreamResponse,
	})

	router := httpapi.NewRouter(httpapi.RouterDeps{
		Logger:         log,
		Proxy:          proxyClient,
		RabbitMQStatus: subscriber.Status,
		SystemStatus:   statusStore.Snapshot,
	})

	srv := &http.Server{
		Addr:              cfg.Server.Addr(),
		Handler:           router,
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      cfg.Upstreams.AITimeout + 5*time.Second,
		IdleTimeout:       60 * time.Second,
	}

	errCh := make(chan error, 1)
	go func() {
		log.Info(
			"api-gateway escuchando",
			"addr", cfg.Server.Addr(),
			"rabbitmq_mode", cfg.RabbitMQ.Mode,
			"rabbitmq_exchange", cfg.RabbitMQ.Exchange,
		)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			errCh <- err
		}
		close(errCh)
	}()

	select {
	case err := <-errCh:
		return err
	case <-ctx.Done():
		log.Info("señal de apagado recibida, cerrando api-gateway")
		shutdownCtx, cancel := context.WithTimeout(context.Background(), cfg.Server.ShutdownTimeout)
		defer cancel()

		if err := srv.Shutdown(shutdownCtx); err != nil {
			return err
		}
		log.Info("api-gateway detenido correctamente")
		return nil
	}
}
