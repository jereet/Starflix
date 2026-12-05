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
	defaultPort                  = 8000
	defaultCatalogTimeout        = 2 * time.Second
	defaultPublishConfirmTimeout = 3 * time.Second
	defaultShutdownTimeout       = 10 * time.Second
)

// Config contains every runtime setting of interaction-service.
type Config struct {
	Port                  int
	RabbitMQURL           string
	CatalogServiceURL     string
	CatalogTimeout        time.Duration
	PublishConfirmTimeout time.Duration
	ShutdownTimeout       time.Duration
	LogLevel              slog.Level
}

// Load reads and validates the environment.
func Load() (Config, error) {
	cfg := Config{
		Port:                  defaultPort,
		CatalogTimeout:        defaultCatalogTimeout,
		PublishConfirmTimeout: defaultPublishConfirmTimeout,
		ShutdownTimeout:       defaultShutdownTimeout,
		LogLevel:              slog.LevelInfo,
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

	cfg.CatalogServiceURL = strings.TrimRight(strings.TrimSpace(os.Getenv("CATALOG_SERVICE_URL")), "/")
	if cfg.CatalogServiceURL == "" {
		return Config{}, fmt.Errorf("CATALOG_SERVICE_URL is required")
	}
	if err := validateHTTPURL("CATALOG_SERVICE_URL", cfg.CatalogServiceURL); err != nil {
		return Config{}, err
	}

	if cfg.CatalogTimeout, err = envMilliseconds("CATALOG_TIMEOUT_MS", cfg.CatalogTimeout); err != nil {
		return Config{}, err
	}
	if cfg.PublishConfirmTimeout, err = envMilliseconds("PUBLISH_CONFIRM_TIMEOUT_MS", cfg.PublishConfirmTimeout); err != nil {
		return Config{}, err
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
