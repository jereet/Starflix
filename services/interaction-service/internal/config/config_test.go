package config

import (
	"log/slog"
	"testing"
	"time"
)

var envKeys = []string{
	"PORT",
	"RABBITMQ_URL",
	"CATALOG_SERVICE_URL",
	"CATALOG_TIMEOUT_MS",
	"PUBLISH_CONFIRM_TIMEOUT_MS",
	"SHUTDOWN_TIMEOUT_MS",
	"LOG_LEVEL",
}

func clearEnv(t *testing.T) {
	t.Helper()
	for _, key := range envKeys {
		t.Setenv(key, "")
	}
}

func setRequiredEnv(t *testing.T) {
	t.Helper()
	t.Setenv("RABBITMQ_URL", "amqp://starflix:starflix@rabbitmq:5672/")
	t.Setenv("CATALOG_SERVICE_URL", "http://catalog-service:8000")
}

func TestLoadDefaults(t *testing.T) {
	clearEnv(t)
	setRequiredEnv(t)

	cfg, err := Load()
	if err != nil {
		t.Fatalf("Load() error = %v", err)
	}

	if cfg.Port != 8000 {
		t.Errorf("Port = %d, want 8000", cfg.Port)
	}
	if cfg.CatalogTimeout != 2*time.Second {
		t.Errorf("CatalogTimeout = %v, want 2s", cfg.CatalogTimeout)
	}
	if cfg.PublishConfirmTimeout != 3*time.Second {
		t.Errorf("PublishConfirmTimeout = %v, want 3s", cfg.PublishConfirmTimeout)
	}
	if cfg.ShutdownTimeout != 10*time.Second {
		t.Errorf("ShutdownTimeout = %v, want 10s", cfg.ShutdownTimeout)
	}
	if cfg.LogLevel != slog.LevelInfo {
		t.Errorf("LogLevel = %v, want info", cfg.LogLevel)
	}
}

func TestLoadCustomValues(t *testing.T) {
	clearEnv(t)
	setRequiredEnv(t)
	t.Setenv("PORT", "9000")
	t.Setenv("CATALOG_SERVICE_URL", "http://catalog-service:8000/")
	t.Setenv("CATALOG_TIMEOUT_MS", "1500")
	t.Setenv("PUBLISH_CONFIRM_TIMEOUT_MS", "2500")
	t.Setenv("SHUTDOWN_TIMEOUT_MS", "4000")
	t.Setenv("LOG_LEVEL", "debug")

	cfg, err := Load()
	if err != nil {
		t.Fatalf("Load() error = %v", err)
	}

	if cfg.Port != 9000 {
		t.Errorf("Port = %d, want 9000", cfg.Port)
	}
	if cfg.CatalogServiceURL != "http://catalog-service:8000" {
		t.Errorf("CatalogServiceURL = %q, want trailing slash trimmed", cfg.CatalogServiceURL)
	}
	if cfg.CatalogTimeout != 1500*time.Millisecond {
		t.Errorf("CatalogTimeout = %v, want 1.5s", cfg.CatalogTimeout)
	}
	if cfg.PublishConfirmTimeout != 2500*time.Millisecond {
		t.Errorf("PublishConfirmTimeout = %v, want 2.5s", cfg.PublishConfirmTimeout)
	}
	if cfg.ShutdownTimeout != 4*time.Second {
		t.Errorf("ShutdownTimeout = %v, want 4s", cfg.ShutdownTimeout)
	}
	if cfg.LogLevel != slog.LevelDebug {
		t.Errorf("LogLevel = %v, want debug", cfg.LogLevel)
	}
}

func TestLoadMissingRequiredValues(t *testing.T) {
	tests := []struct {
		name string
		key  string
	}{
		{name: "rabbitmq url", key: "RABBITMQ_URL"},
		{name: "catalog url", key: "CATALOG_SERVICE_URL"},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			clearEnv(t)
			setRequiredEnv(t)
			t.Setenv(test.key, "")

			if _, err := Load(); err == nil {
				t.Fatalf("Load() error = nil, want error for %s", test.key)
			}
		})
	}
}

func TestLoadInvalidValues(t *testing.T) {
	tests := []struct {
		name  string
		key   string
		value string
	}{
		{name: "port not a number", key: "PORT", value: "abc"},
		{name: "port too low", key: "PORT", value: "0"},
		{name: "port too high", key: "PORT", value: "70000"},
		{name: "rabbitmq scheme", key: "RABBITMQ_URL", value: "http://rabbitmq:5672/"},
		{name: "catalog scheme", key: "CATALOG_SERVICE_URL", value: "ftp://catalog-service"},
		{name: "catalog timeout", key: "CATALOG_TIMEOUT_MS", value: "0"},
		{name: "confirm timeout", key: "PUBLISH_CONFIRM_TIMEOUT_MS", value: "-1"},
		{name: "log level", key: "LOG_LEVEL", value: "verbose"},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			clearEnv(t)
			setRequiredEnv(t)
			t.Setenv(test.key, test.value)

			if _, err := Load(); err == nil {
				t.Fatalf("Load() error = nil, want error for %s=%q", test.key, test.value)
			}
		})
	}
}
