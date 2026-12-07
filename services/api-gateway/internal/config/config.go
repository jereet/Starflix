package config

import (
	"errors"
	"fmt"
	"net"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"
)

const (
	defaultHost                     = "0.0.0.0"
	defaultPort                     = 8000
	defaultLogLevel                 = "info"
	defaultShutdownTimeoutMs        = 10000
	defaultCatalogServiceURL        = "http://catalog-service:3001"
	defaultRecommendationServiceURL = "http://recommendation-service:3002"
	defaultInteractionServiceURL    = "http://interaction-service:3003"
	defaultCleaningServiceURL       = "http://cleaning-service:3004"
	defaultAIServiceURL             = "http://ai-service:3005"
	defaultUpstreamTimeoutMs        = 5000
	defaultAIUpstreamTimeoutMs      = 30000
	defaultRabbitMQMode             = "amqp"
	defaultRabbitMQURL              = "amqp://starflix:starflix@rabbitmq:5672/"
	defaultRabbitMQExchange         = "starflix.events"
	defaultRabbitMQReconnectMs      = 3000
)

const (
	RabbitMQModeAMQP = "amqp"
	RabbitMQModeMock = "mock"
)

// ServerConfig agrupa los parámetros de red, logging y apagado del servidor HTTP.
type ServerConfig struct {
	Host            string
	Port            int
	LogLevel        string
	ShutdownTimeout time.Duration
}

// Addr devuelve la dirección en formato host:port para http.Server.
func (s ServerConfig) Addr() string {
	return net.JoinHostPort(s.Host, strconv.Itoa(s.Port))
}

// UpstreamsConfig agrupa las URLs base y timeouts de los microservicios internos.
type UpstreamsConfig struct {
	CatalogURL        string
	RecommendationURL string
	InteractionURL    string
	CleaningURL       string
	AIURL             string
	DefaultTimeout    time.Duration
	AITimeout         time.Duration
}

// RabbitMQConfig agrupa la configuración del consumidor de eventos en RabbitMQ.
type RabbitMQConfig struct {
	Mode           string
	URL            string
	Exchange       string
	ReconnectDelay time.Duration
}

// Config representa la configuración completa y validada del API Gateway.
type Config struct {
	Server    ServerConfig
	Upstreams UpstreamsConfig
	RabbitMQ  RabbitMQConfig
}

// Load carga y valida la configuración desde las variables de entorno del proceso.
func Load() (Config, error) {
	return LoadFromLookup(os.LookupEnv)
}

// LoadFromLookup carga y valida la configuración usando una función de búsqueda inyectable.
func LoadFromLookup(lookup func(string) (string, bool)) (Config, error) {
	var errs []error

	host := stringOrDefault(lookup, "HOST", defaultHost)
	port := intInRangeOrDefault(lookup, "PORT", defaultPort, 1, 65535, &errs)
	logLevel := enumOrDefault(lookup, "LOG_LEVEL", defaultLogLevel, []string{"debug", "info", "warn", "error"}, &errs)
	shutdownTimeout := positiveDurationMsOrDefault(lookup, "SHUTDOWN_TIMEOUT_MS", defaultShutdownTimeoutMs, &errs)

	catalogURL := httpURLOrDefault(lookup, "CATALOG_SERVICE_URL", defaultCatalogServiceURL, &errs)
	recommendationURL := httpURLOrDefault(lookup, "RECOMMENDATION_SERVICE_URL", defaultRecommendationServiceURL, &errs)
	interactionURL := httpURLOrDefault(lookup, "INTERACTION_SERVICE_URL", defaultInteractionServiceURL, &errs)
	cleaningURL := httpURLOrDefault(lookup, "CLEANING_SERVICE_URL", defaultCleaningServiceURL, &errs)
	aiURL := httpURLOrDefault(lookup, "AI_SERVICE_URL", defaultAIServiceURL, &errs)

	defaultTimeout := positiveDurationMsOrDefault(lookup, "DEFAULT_UPSTREAM_TIMEOUT_MS", defaultUpstreamTimeoutMs, &errs)
	aiTimeout := positiveDurationMsOrDefault(lookup, "AI_UPSTREAM_TIMEOUT_MS", defaultAIUpstreamTimeoutMs, &errs)

	rabbitMode := enumOrDefault(lookup, "RABBITMQ_MODE", defaultRabbitMQMode, []string{RabbitMQModeAMQP, RabbitMQModeMock}, &errs)
	rabbitExchange := stringOrDefault(lookup, "RABBITMQ_EXCHANGE", defaultRabbitMQExchange)
	rabbitReconnect := positiveDurationMsOrDefault(lookup, "RABBITMQ_RECONNECT_MS", defaultRabbitMQReconnectMs, &errs)

	rabbitURL := stringOrDefault(lookup, "RABBITMQ_URL", defaultRabbitMQURL)
	if rabbitMode == RabbitMQModeAMQP {
		if err := validateAMQPURL("RABBITMQ_URL", rabbitURL); err != nil {
			errs = append(errs, err)
		}
	}

	if len(errs) > 0 {
		return Config{}, errors.Join(errs...)
	}

	return Config{
		Server: ServerConfig{
			Host:            host,
			Port:            port,
			LogLevel:        logLevel,
			ShutdownTimeout: shutdownTimeout,
		},
		Upstreams: UpstreamsConfig{
			CatalogURL:        catalogURL,
			RecommendationURL: recommendationURL,
			InteractionURL:    interactionURL,
			CleaningURL:       cleaningURL,
			AIURL:             aiURL,
			DefaultTimeout:    defaultTimeout,
			AITimeout:         aiTimeout,
		},
		RabbitMQ: RabbitMQConfig{
			Mode:           rabbitMode,
			URL:            rabbitURL,
			Exchange:       rabbitExchange,
			ReconnectDelay: rabbitReconnect,
		},
	}, nil
}

func stringOrDefault(lookup func(string) (string, bool), key, fallback string) string {
	raw, ok := lookup(key)
	if !ok {
		return fallback
	}
	trimmed := strings.TrimSpace(raw)
	if trimmed == "" {
		return fallback
	}
	return trimmed
}

func intInRangeOrDefault(lookup func(string) (string, bool), key string, fallback, minVal, maxVal int, errs *[]error) int {
	raw, ok := lookup(key)
	if !ok || strings.TrimSpace(raw) == "" {
		return fallback
	}
	val, err := strconv.Atoi(strings.TrimSpace(raw))
	if err != nil || val < minVal || val > maxVal {
		*errs = append(*errs, fmt.Errorf("%s debe ser un entero entre %d y %d (recibido: %q)", key, minVal, maxVal, raw))
		return fallback
	}
	return val
}

func positiveDurationMsOrDefault(lookup func(string) (string, bool), key string, fallbackMs int, errs *[]error) time.Duration {
	raw, ok := lookup(key)
	if !ok || strings.TrimSpace(raw) == "" {
		return time.Duration(fallbackMs) * time.Millisecond
	}
	val, err := strconv.Atoi(strings.TrimSpace(raw))
	if err != nil || val <= 0 {
		*errs = append(*errs, fmt.Errorf("%s debe ser un entero positivo en milisegundos (recibido: %q)", key, raw))
		return time.Duration(fallbackMs) * time.Millisecond
	}
	return time.Duration(val) * time.Millisecond
}

func enumOrDefault(lookup func(string) (string, bool), key, fallback string, allowed []string, errs *[]error) string {
	raw, ok := lookup(key)
	if !ok || strings.TrimSpace(raw) == "" {
		return fallback
	}
	normalized := strings.ToLower(strings.TrimSpace(raw))
	for _, option := range allowed {
		if normalized == option {
			return normalized
		}
	}
	*errs = append(*errs, fmt.Errorf("%s debe ser uno de [%s] (recibido: %q)", key, strings.Join(allowed, ", "), raw))
	return fallback
}

func httpURLOrDefault(lookup func(string) (string, bool), key, fallback string, errs *[]error) string {
	raw := stringOrDefault(lookup, key, fallback)
	parsed, err := url.Parse(raw)
	if err != nil || (parsed.Scheme != "http" && parsed.Scheme != "https") || parsed.Host == "" {
		*errs = append(*errs, fmt.Errorf("%s debe ser una URL HTTP/HTTPS válida con host (recibido: %q)", key, raw))
		return fallback
	}
	return strings.TrimRight(raw, "/")
}

func validateAMQPURL(key, raw string) error {
	parsed, err := url.Parse(raw)
	if err != nil || (parsed.Scheme != "amqp" && parsed.Scheme != "amqps") || parsed.Host == "" {
		return fmt.Errorf("%s debe ser una URL AMQP/AMQPS válida con host (recibido: %q)", key, raw)
	}
	return nil
}
