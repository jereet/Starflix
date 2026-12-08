package config

import (
	"log/slog"
	"testing"
	"time"
)

var envKeys = []string{
	"PORT",
	"RABBITMQ_URL",
	"REPOSITORY_URL",
	"REPOSITORY_TIMEOUT_MS",
	"CONCURRENCY",
	"PREFETCH",
	"RETRY_INITIAL_MS",
	"RETRY_MAX_MS",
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
	t.Setenv("REPOSITORY_URL", "http://repository:8000")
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
	if cfg.RepositoryTimeout != 5*time.Second {
		t.Errorf("RepositoryTimeout = %v, want 5s", cfg.RepositoryTimeout)
	}
	if cfg.Concurrency != 4 {
		t.Errorf("Concurrency = %d, want 4", cfg.Concurrency)
	}
	if cfg.Prefetch != 4 {
		t.Errorf("Prefetch = %d, want 4", cfg.Prefetch)
	}
	if cfg.RetryInitial != time.Second {
		t.Errorf("RetryInitial = %v, want 1s", cfg.RetryInitial)
	}
	if cfg.RetryMax != 30*time.Second {
		t.Errorf("RetryMax = %v, want 30s", cfg.RetryMax)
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
	t.Setenv("REPOSITORY_URL", "http://repository:8000/")
	t.Setenv("REPOSITORY_TIMEOUT_MS", "1500")
	t.Setenv("CONCURRENCY", "8")
	t.Setenv("PREFETCH", "16")
	t.Setenv("RETRY_INITIAL_MS", "250")
	t.Setenv("RETRY_MAX_MS", "5000")
	t.Setenv("SHUTDOWN_TIMEOUT_MS", "4000")
	t.Setenv("LOG_LEVEL", "debug")

	cfg, err := Load()
	if err != nil {
		t.Fatalf("Load() error = %v", err)
	}

	if cfg.Port != 9000 {
		t.Errorf("Port = %d, want 9000", cfg.Port)
	}
	if cfg.RepositoryURL != "http://repository:8000" {
		t.Errorf("RepositoryURL = %q, want trailing slash trimmed", cfg.RepositoryURL)
	}
	if cfg.RepositoryTimeout != 1500*time.Millisecond {
		t.Errorf("RepositoryTimeout = %v, want 1.5s", cfg.RepositoryTimeout)
	}
	if cfg.Concurrency != 8 {
		t.Errorf("Concurrency = %d, want 8", cfg.Concurrency)
	}
	if cfg.Prefetch != 16 {
		t.Errorf("Prefetch = %d, want 16", cfg.Prefetch)
	}
	if cfg.RetryInitial != 250*time.Millisecond {
		t.Errorf("RetryInitial = %v, want 250ms", cfg.RetryInitial)
	}
	if cfg.RetryMax != 5*time.Second {
		t.Errorf("RetryMax = %v, want 5s", cfg.RetryMax)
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
		{name: "repository url", key: "REPOSITORY_URL"},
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
		{name: "repository scheme", key: "REPOSITORY_URL", value: "ftp://repository"},
		{name: "repository timeout", key: "REPOSITORY_TIMEOUT_MS", value: "0"},
		{name: "concurrency too low", key: "CONCURRENCY", value: "0"},
		{name: "concurrency too high", key: "CONCURRENCY", value: "65"},
		{name: "prefetch too low", key: "PREFETCH", value: "0"},
		{name: "retry initial", key: "RETRY_INITIAL_MS", value: "0"},
		{name: "retry max below initial", key: "RETRY_MAX_MS", value: "500"},
		{name: "shutdown timeout", key: "SHUTDOWN_TIMEOUT_MS", value: "-1"},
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
