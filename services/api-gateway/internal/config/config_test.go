package config

import (
	"strings"
	"testing"
	"time"
)

func emptyLookup(string) (string, bool) {
	return "", false
}

func mapLookup(values map[string]string) func(string) (string, bool) {
	return func(key string) (string, bool) {
		v, ok := values[key]
		return v, ok
	}
}

func TestLoadFromLookupDefaults(t *testing.T) {
	cfg, err := LoadFromLookup(emptyLookup)
	if err != nil {
		t.Fatalf("esperaba carga exitosa con defaults, obtuvo error: %v", err)
	}

	if cfg.Server.Host != "0.0.0.0" {
		t.Errorf("Host = %q, esperaba %q", cfg.Server.Host, "0.0.0.0")
	}
	if cfg.Server.Port != 8000 {
		t.Errorf("Port = %d, esperaba %d", cfg.Server.Port, 8000)
	}
	if cfg.Server.Addr() != "0.0.0.0:8000" {
		t.Errorf("Addr() = %q, esperaba %q", cfg.Server.Addr(), "0.0.0.0:8000")
	}
	if cfg.Server.LogLevel != "info" {
		t.Errorf("LogLevel = %q, esperaba %q", cfg.Server.LogLevel, "info")
	}
	if cfg.Server.ShutdownTimeout != 10*time.Second {
		t.Errorf("ShutdownTimeout = %v, esperaba %v", cfg.Server.ShutdownTimeout, 10*time.Second)
	}
	if cfg.Upstreams.CatalogURL != "http://catalog-service:3001" {
		t.Errorf("CatalogURL = %q, esperaba %q", cfg.Upstreams.CatalogURL, "http://catalog-service:3001")
	}
	if cfg.Upstreams.RecommendationURL != "http://recommendation-service:3002" {
		t.Errorf("RecommendationURL = %q, esperaba %q", cfg.Upstreams.RecommendationURL, "http://recommendation-service:3002")
	}
	if cfg.Upstreams.InteractionURL != "http://interaction-service:3003" {
		t.Errorf("InteractionURL = %q, esperaba %q", cfg.Upstreams.InteractionURL, "http://interaction-service:3003")
	}
	if cfg.Upstreams.CleaningURL != "http://cleaning-service:3004" {
		t.Errorf("CleaningURL = %q, esperaba %q", cfg.Upstreams.CleaningURL, "http://cleaning-service:3004")
	}
	if cfg.Upstreams.AIURL != "http://ai-service:3005" {
		t.Errorf("AIURL = %q, esperaba %q", cfg.Upstreams.AIURL, "http://ai-service:3005")
	}
	if cfg.Upstreams.DefaultTimeout != 5*time.Second {
		t.Errorf("DefaultTimeout = %v, esperaba %v", cfg.Upstreams.DefaultTimeout, 5*time.Second)
	}
	if cfg.Upstreams.AITimeout != 30*time.Second {
		t.Errorf("AITimeout = %v, esperaba %v", cfg.Upstreams.AITimeout, 30*time.Second)
	}
	if cfg.RabbitMQ.Mode != RabbitMQModeAMQP {
		t.Errorf("RabbitMQ.Mode = %q, esperaba %q", cfg.RabbitMQ.Mode, RabbitMQModeAMQP)
	}
	if cfg.RabbitMQ.Exchange != "starflix.events" {
		t.Errorf("RabbitMQ.Exchange = %q, esperaba %q", cfg.RabbitMQ.Exchange, "starflix.events")
	}
	if cfg.RabbitMQ.ReconnectDelay != 3*time.Second {
		t.Errorf("RabbitMQ.ReconnectDelay = %v, esperaba %v", cfg.RabbitMQ.ReconnectDelay, 3*time.Second)
	}
}

func TestLoadFromLookupOverrides(t *testing.T) {
	env := map[string]string{
		"HOST":                        "127.0.0.1",
		"PORT":                        "9090",
		"LOG_LEVEL":                   " DEBUG ",
		"SHUTDOWN_TIMEOUT_MS":         "2500",
		"CATALOG_SERVICE_URL":         "http://localhost:4001/",
		"RECOMMENDATION_SERVICE_URL":  "https://rec.internal:443///",
		"INTERACTION_SERVICE_URL":     "http://localhost:4003",
		"CLEANING_SERVICE_URL":        "http://localhost:4004",
		"AI_SERVICE_URL":              "http://localhost:4005",
		"DEFAULT_UPSTREAM_TIMEOUT_MS": "1500",
		"AI_UPSTREAM_TIMEOUT_MS":      "45000",
		"RABBITMQ_MODE":               "MOCK",
		"RABBITMQ_URL":                "not-validated-in-mock-mode",
		"RABBITMQ_EXCHANGE":           "custom.events",
		"RABBITMQ_RECONNECT_MS":       "1000",
	}

	cfg, err := LoadFromLookup(mapLookup(env))
	if err != nil {
		t.Fatalf("esperaba carga exitosa con overrides, obtuvo error: %v", err)
	}

	if cfg.Server.Addr() != "127.0.0.1:9090" {
		t.Errorf("Addr() = %q, esperaba %q", cfg.Server.Addr(), "127.0.0.1:9090")
	}
	if cfg.Server.LogLevel != "debug" {
		t.Errorf("LogLevel = %q, esperaba %q", cfg.Server.LogLevel, "debug")
	}
	if cfg.Server.ShutdownTimeout != 2500*time.Millisecond {
		t.Errorf("ShutdownTimeout = %v, esperaba %v", cfg.Server.ShutdownTimeout, 2500*time.Millisecond)
	}
	if cfg.Upstreams.CatalogURL != "http://localhost:4001" {
		t.Errorf("CatalogURL = %q, esperaba sin barra final", cfg.Upstreams.CatalogURL)
	}
	if cfg.Upstreams.RecommendationURL != "https://rec.internal:443" {
		t.Errorf("RecommendationURL = %q, esperaba sin barras finales", cfg.Upstreams.RecommendationURL)
	}
	if cfg.Upstreams.DefaultTimeout != 1500*time.Millisecond {
		t.Errorf("DefaultTimeout = %v, esperaba %v", cfg.Upstreams.DefaultTimeout, 1500*time.Millisecond)
	}
	if cfg.Upstreams.AITimeout != 45*time.Second {
		t.Errorf("AITimeout = %v, esperaba %v", cfg.Upstreams.AITimeout, 45*time.Second)
	}
	if cfg.RabbitMQ.Mode != RabbitMQModeMock {
		t.Errorf("RabbitMQ.Mode = %q, esperaba %q", cfg.RabbitMQ.Mode, RabbitMQModeMock)
	}
	if cfg.RabbitMQ.Exchange != "custom.events" {
		t.Errorf("RabbitMQ.Exchange = %q, esperaba %q", cfg.RabbitMQ.Exchange, "custom.events")
	}
	if cfg.RabbitMQ.ReconnectDelay != time.Second {
		t.Errorf("RabbitMQ.ReconnectDelay = %v, esperaba %v", cfg.RabbitMQ.ReconnectDelay, time.Second)
	}
}

func TestLoadFromLookupValidationErrors(t *testing.T) {
	tests := []struct {
		name           string
		env            map[string]string
		wantErrContain string
	}{
		{
			name:           "puerto no numérico",
			env:            map[string]string{"PORT": "abc"},
			wantErrContain: "PORT",
		},
		{
			name:           "puerto fuera de rango inferior",
			env:            map[string]string{"PORT": "0"},
			wantErrContain: "PORT",
		},
		{
			name:           "puerto fuera de rango superior",
			env:            map[string]string{"PORT": "70000"},
			wantErrContain: "PORT",
		},
		{
			name:           "log level inválido",
			env:            map[string]string{"LOG_LEVEL": "trace"},
			wantErrContain: "LOG_LEVEL",
		},
		{
			name:           "shutdown timeout cero",
			env:            map[string]string{"SHUTDOWN_TIMEOUT_MS": "0"},
			wantErrContain: "SHUTDOWN_TIMEOUT_MS",
		},
		{
			name:           "upstream timeout negativo",
			env:            map[string]string{"DEFAULT_UPSTREAM_TIMEOUT_MS": "-50"},
			wantErrContain: "DEFAULT_UPSTREAM_TIMEOUT_MS",
		},
		{
			name:           "ai timeout no numérico",
			env:            map[string]string{"AI_UPSTREAM_TIMEOUT_MS": "lento"},
			wantErrContain: "AI_UPSTREAM_TIMEOUT_MS",
		},
		{
			name:           "upstream URL sin esquema HTTP",
			env:            map[string]string{"CATALOG_SERVICE_URL": "ftp://catalog:3001"},
			wantErrContain: "CATALOG_SERVICE_URL",
		},
		{
			name:           "upstream URL sin host",
			env:            map[string]string{"AI_SERVICE_URL": "http:///solo-path"},
			wantErrContain: "AI_SERVICE_URL",
		},
		{
			name:           "rabbitmq mode desconocido",
			env:            map[string]string{"RABBITMQ_MODE": "kafka"},
			wantErrContain: "RABBITMQ_MODE",
		},
		{
			name:           "rabbitmq URL inválida en modo amqp",
			env:            map[string]string{"RABBITMQ_MODE": "amqp", "RABBITMQ_URL": "http://rabbitmq:5672"},
			wantErrContain: "RABBITMQ_URL",
		},
		{
			name:           "rabbitmq reconnect negativo",
			env:            map[string]string{"RABBITMQ_RECONNECT_MS": "-1"},
			wantErrContain: "RABBITMQ_RECONNECT_MS",
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			_, err := LoadFromLookup(mapLookup(tc.env))
			if err == nil {
				t.Fatalf("esperaba error conteniendo %q, obtuvo nil", tc.wantErrContain)
			}
			if !strings.Contains(err.Error(), tc.wantErrContain) {
				t.Errorf("error %q no contiene %q", err.Error(), tc.wantErrContain)
			}
		})
	}
}

func TestLoadFromLookupAggregatesMultipleErrors(t *testing.T) {
	env := map[string]string{
		"PORT":                "99999",
		"CATALOG_SERVICE_URL": "invalida",
		"RABBITMQ_MODE":       "otro",
	}

	_, err := LoadFromLookup(mapLookup(env))
	if err == nil {
		t.Fatal("esperaba múltiples errores agregados, obtuvo nil")
	}

	for _, expected := range []string{"PORT", "CATALOG_SERVICE_URL", "RABBITMQ_MODE"} {
		if !strings.Contains(err.Error(), expected) {
			t.Errorf("error agregado %q debería mencionar %q", err.Error(), expected)
		}
	}
}

func TestLoadUsesProcessEnvironment(t *testing.T) {
	t.Setenv("PORT", "8123")
	t.Setenv("RABBITMQ_MODE", "mock")

	cfg, err := Load()
	if err != nil {
		t.Fatalf("Load() devolvió error inesperado: %v", err)
	}
	if cfg.Server.Port != 8123 {
		t.Errorf("Port = %d, esperaba 8123", cfg.Server.Port)
	}
	if cfg.RabbitMQ.Mode != RabbitMQModeMock {
		t.Errorf("RabbitMQ.Mode = %q, esperaba %q", cfg.RabbitMQ.Mode, RabbitMQModeMock)
	}
}
