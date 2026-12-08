package config

import (
	"fmt"
	"log/slog"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"
)

const (
	defaultPort              = 8000
	defaultRepositoryTimeout = 5 * time.Second
	defaultConcurrency       = 4
	defaultRetryInitial      = time.Second
	defaultRetryMax          = 30 * time.Second
	defaultShutdownTimeout   = 10 * time.Second

	maxConcurrency = 64
	maxPrefetch    = 1000
)

// Config contains every runtime setting of interaction-worker.
type Config struct {
	Port              int
	RabbitMQURL       string
	RepositoryURL     string
	RepositoryTimeout time.Duration
	Concurrency       int
	Prefetch          int
	RetryInitial      time.Duration
	RetryMax          time.Duration
	ShutdownTimeout   time.Duration
	LogLevel          slog.Level
}

// Load reads and validates the environment.
func Load() (Config, error) {
	cfg := Config{
		Port:              defaultPort,
		RepositoryTimeout: defaultRepositoryTimeout,
		Concurrency:       defaultConcurrency,
		Prefetch:          0,
		RetryInitial:      defaultRetryInitial,
		RetryMax:          defaultRetryMax,
		ShutdownTimeout:   defaultShutdownTimeout,
		LogLevel:          slog.LevelInfo,
	}

	var err error
	if cfg.Port, err = envInt("PORT", cfg.Port); err != nil {
		return Config{}, err
	}
	if cfg.Port < 1 || cfg.Port > 65535 {
		return Config{}, fmt.Errorf("PORT must be between 1 and 65535")
	}

	cfg.RabbitMQURL = strings.TrimSpace(os.Getenv("RABBITMQ_URL"))
	if cfg.RabbitMQURL == "" {
		return Config{}, fmt.Errorf("RABBITMQ_URL is required")
	}
	if err := validateRabbitMQURL(cfg.RabbitMQURL); err != nil {
		return Config{}, err
	}

	cfg.RepositoryURL = strings.TrimRight(strings.TrimSpace(os.Getenv("REPOSITORY_URL")), "/")
	if cfg.RepositoryURL == "" {
		return Config{}, fmt.Errorf("REPOSITORY_URL is required")
	}
	if err := validateHTTPURL("REPOSITORY_URL", cfg.RepositoryURL); err != nil {
		return Config{}, err
	}

	if cfg.RepositoryTimeout, err = envMilliseconds("REPOSITORY_TIMEOUT_MS", cfg.RepositoryTimeout); err != nil {
		return Config{}, err
	}

	if cfg.Concurrency, err = envInt("CONCURRENCY", cfg.Concurrency); err != nil {
		return Config{}, err
	}
	if cfg.Concurrency < 1 || cfg.Concurrency > maxConcurrency {
		return Config{}, fmt.Errorf("CONCURRENCY must be between 1 and %d", maxConcurrency)
	}

	if cfg.Prefetch, err = envInt("PREFETCH", cfg.Concurrency); err != nil {
		return Config{}, err
	}
	if cfg.Prefetch < 1 || cfg.Prefetch > maxPrefetch {
		return Config{}, fmt.Errorf("PREFETCH must be between 1 and %d", maxPrefetch)
	}

	if cfg.RetryInitial, err = envMilliseconds("RETRY_INITIAL_MS", cfg.RetryInitial); err != nil {
		return Config{}, err
	}
	if cfg.RetryMax, err = envMilliseconds("RETRY_MAX_MS", cfg.RetryMax); err != nil {
		return Config{}, err
	}
	if cfg.RetryMax < cfg.RetryInitial {
		return Config{}, fmt.Errorf("RETRY_MAX_MS must be greater than or equal to RETRY_INITIAL_MS")
	}

	if cfg.ShutdownTimeout, err = envMilliseconds("SHUTDOWN_TIMEOUT_MS", cfg.ShutdownTimeout); err != nil {
		return Config{}, err
	}

	cfg.LogLevel, err = parseLogLevel(os.Getenv("LOG_LEVEL"))
	if err != nil {
		return Config{}, err
	}

	return cfg, nil
}

func envInt(name string, fallback int) (int, error) {
	raw := strings.TrimSpace(os.Getenv(name))
	if raw == "" {
		return fallback, nil
	}
	value, err := strconv.Atoi(raw)
	if err != nil {
		return 0, fmt.Errorf("%s must be an integer: %w", name, err)
	}
	return value, nil
}

func envMilliseconds(name string, fallback time.Duration) (time.Duration, error) {
	value, err := envInt(name, int(fallback/time.Millisecond))
	if err != nil {
		return 0, err
	}
	if value <= 0 {
		return 0, fmt.Errorf("%s must be greater than zero", name)
	}
	return time.Duration(value) * time.Millisecond, nil
}

func parseLogLevel(raw string) (slog.Level, error) {
	switch strings.ToLower(strings.TrimSpace(raw)) {
	case "", "info":
		return slog.LevelInfo, nil
	case "debug":
		return slog.LevelDebug, nil
	case "warn", "warning":
		return slog.LevelWarn, nil
	case "error":
		return slog.LevelError, nil
	default:
		return 0, fmt.Errorf("LOG_LEVEL must be one of debug, info, warn or error")
	}
}

func validateRabbitMQURL(raw string) error {
	parsed, err := url.Parse(raw)
	if err != nil {
		return fmt.Errorf("RABBITMQ_URL is invalid: %w", err)
	}
	if parsed.Scheme != "amqp" && parsed.Scheme != "amqps" {
		return fmt.Errorf("RABBITMQ_URL must use the amqp or amqps scheme")
	}
	if parsed.Host == "" {
		return fmt.Errorf("RABBITMQ_URL must include a host")
	}
	return nil
}

func validateHTTPURL(name, raw string) error {
	parsed, err := url.Parse(raw)
	if err != nil {
		return fmt.Errorf("%s is invalid: %w", name, err)
	}
	if parsed.Scheme != "http" && parsed.Scheme != "https" {
		return fmt.Errorf("%s must use the http or https scheme", name)
	}
	if parsed.Host == "" {
		return fmt.Errorf("%s must include a host", name)
	}
	return nil
}
