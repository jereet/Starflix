package proxy

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"

	"starflix/api-gateway/internal/config"
)

// Service identifica un microservicio interno destino en backend_net.
type Service string

const (
	ServiceCatalog        Service = "catalog-service"
	ServiceRecommendation Service = "recommendation-service"
	ServiceInteraction    Service = "interaction-service"
	ServiceCleaning       Service = "cleaning-service"
	ServiceAI             Service = "ai-service"
)

const (
	codeUpstreamUnavailable = "UPSTREAM_UNAVAILABLE"
	contentTypeJSON         = "application/json; charset=utf-8"
	headerRequestID         = "X-Request-Id"
	defaultMaxResponseBytes = 10 << 20 // 10 MiB
)

var allowedResponseHeaders = []string{
	"Content-Type",
	"X-Catalog-Partial",
	"X-Curation-Status",
	"Cache-Control",
	"Retry-After",
}

// ResponseObserver recibe notificaciones pasivas de las respuestas de microservicios
// (utilizado para actualizar señales de estado sin consultar a Repository).
type ResponseObserver func(service Service, statusCode int, headers http.Header)

// ClientOptions configura la instancia del cliente proxy hacia los upstreams.
type ClientOptions struct {
	Upstreams        config.UpstreamsConfig
	Logger           *slog.Logger
	Observer         ResponseObserver
	HTTPClient       *http.Client
	MaxResponseBytes int64
}

// ForwardOptions define los parámetros de una solicitud a reenviar a un upstream.
type ForwardOptions struct {
	Service   Service
	Method    string
	Path      string
	Query     url.Values
	Body      []byte
	RequestID string
}

type upstreamEndpoint struct {
	baseURL     string
	timeout     time.Duration
	displayName string
}

// Client gestiona el reenvío HTTP con timeouts, pool de conexiones y normalización de errores.
type Client struct {
	httpClient       *http.Client
	endpoints        map[Service]upstreamEndpoint
	logger           *slog.Logger
	observer         ResponseObserver
	maxResponseBytes int64
}

// NewClient crea un cliente proxy listo para enrutar hacia los 5 microservicios internos.
func NewClient(opts ClientOptions) *Client {
	httpClient := opts.HTTPClient
	if httpClient == nil {
		transport := &http.Transport{
			Proxy: http.ProxyFromEnvironment,
			DialContext: (&net.Dialer{
				Timeout:   3 * time.Second,
				KeepAlive: 30 * time.Second,
			}).DialContext,
			ForceAttemptHTTP2:     true,
			MaxIdleConns:          100,
			MaxIdleConnsPerHost:   20,
			IdleConnTimeout:       90 * time.Second,
			TLSHandshakeTimeout:   5 * time.Second,
			ExpectContinueTimeout: 1 * time.Second,
		}
		httpClient = &http.Client{
			Transport: transport,
			CheckRedirect: func(*http.Request, []*http.Request) error {
				return http.ErrUseLastResponse
			},
		}
	}

	maxBytes := opts.MaxResponseBytes
	if maxBytes <= 0 {
		maxBytes = defaultMaxResponseBytes
	}

	endpoints := map[Service]upstreamEndpoint{
		ServiceCatalog: {
			baseURL:     strings.TrimRight(opts.Upstreams.CatalogURL, "/"),
			timeout:     opts.Upstreams.DefaultTimeout,
			displayName: "de catálogo",
		},
		ServiceRecommendation: {
			baseURL:     strings.TrimRight(opts.Upstreams.RecommendationURL, "/"),
			timeout:     opts.Upstreams.DefaultTimeout,
			displayName: "de recomendaciones",
		},
		ServiceInteraction: {
			baseURL:     strings.TrimRight(opts.Upstreams.InteractionURL, "/"),
			timeout:     opts.Upstreams.DefaultTimeout,
			displayName: "de interacciones",
		},
		ServiceCleaning: {
			baseURL:     strings.TrimRight(opts.Upstreams.CleaningURL, "/"),
			timeout:     opts.Upstreams.DefaultTimeout,
			displayName: "de auditoría y curación",
		},
		ServiceAI: {
			baseURL:     strings.TrimRight(opts.Upstreams.AIURL, "/"),
			timeout:     opts.Upstreams.AITimeout,
			displayName: "de inteligencia artificial",
		},
	}

	return &Client{
		httpClient:       httpClient,
		endpoints:        endpoints,
		logger:           opts.Logger,
		observer:         opts.Observer,
		maxResponseBytes: maxBytes,
	}
}

// Forward deriva la solicitud al microservicio configurado y escribe la respuesta al cliente.
func (c *Client) Forward(w http.ResponseWriter, r *http.Request, opts ForwardOptions) {
	reqID := resolveRequestID(opts.RequestID, w, r)

	endpoint, ok := c.endpoints[opts.Service]
	if !ok {
		c.logError("servicio upstream no registrado", "service", opts.Service, "request_id", reqID)
		writeUnavailableError(w, "solicitado")
		return
	}

	method := opts.Method
	if method == "" {
		method = r.Method
	}

	query := opts.Query
	if query == nil {
		query = r.URL.Query()
	}

	targetURL := buildTargetURL(endpoint.baseURL, opts.Path, query)

	ctx, cancel := context.WithTimeout(r.Context(), endpoint.timeout)
	defer cancel()

	var bodyReader io.Reader
	if opts.Body != nil {
		bodyReader = bytes.NewReader(opts.Body)
	}

	upstreamReq, err := http.NewRequestWithContext(ctx, method, targetURL, bodyReader)
	if err != nil {
		c.logError("error al construir request hacia upstream",
			"service", opts.Service,
			"path", opts.Path,
			"request_id", reqID,
			"error", err.Error(),
		)
		writeUnavailableError(w, endpoint.displayName)
		return
	}

	upstreamReq.Header.Set("Accept", "application/json")
	if opts.Body != nil {
		upstreamReq.Header.Set("Content-Type", "application/json")
	}
	if reqID != "" {
		upstreamReq.Header.Set(headerRequestID, reqID)
	}

	resp, err := c.httpClient.Do(upstreamReq)
	if err != nil {
		if errors.Is(r.Context().Err(), context.Canceled) {
			c.logDebug("solicitud cancelada por el cliente antes de respuesta upstream",
				"service", opts.Service,
				"path", opts.Path,
				"request_id", reqID,
			)
			return
		}

		c.logWarn("falla al comunicarse con servicio upstream",
			"service", opts.Service,
			"method", method,
			"path", opts.Path,
			"request_id", reqID,
			"timeout", errors.Is(err, context.DeadlineExceeded) || errors.Is(ctx.Err(), context.DeadlineExceeded),
			"error", err.Error(),
		)
		writeUnavailableError(w, endpoint.displayName)
		return
	}
	defer resp.Body.Close()

	limited := io.LimitReader(resp.Body, c.maxResponseBytes+1)
	respBody, err := io.ReadAll(limited)
	if err != nil {
		c.logWarn("error leyendo respuesta del servicio upstream",
			"service", opts.Service,
			"path", opts.Path,
			"request_id", reqID,
			"error", err.Error(),
		)
		writeUnavailableError(w, endpoint.displayName)
		return
	}
	if int64(len(respBody)) > c.maxResponseBytes {
		c.logError("respuesta upstream excede tamaño máximo permitido",
			"service", opts.Service,
			"path", opts.Path,
			"request_id", reqID,
			"max_bytes", c.maxResponseBytes,
		)
		writeUnavailableError(w, endpoint.displayName)
		return
	}

	if c.observer != nil {
		c.observer(opts.Service, resp.StatusCode, resp.Header.Clone())
	}

	if resp.StatusCode >= http.StatusInternalServerError {
		if !isUniformErrorJSON(respBody) {
			c.logError("respuesta 5xx no estructurada desde upstream normalizada a 503",
				"service", opts.Service,
				"path", opts.Path,
				"upstream_status", resp.StatusCode,
				"request_id", reqID,
			)
			writeUnavailableError(w, endpoint.displayName)
			return
		}

		copyAllowedHeaders(w.Header(), resp.Header)
		if w.Header().Get("Content-Type") == "" {
			w.Header().Set("Content-Type", contentTypeJSON)
		}
		w.WriteHeader(resp.StatusCode)
		_, _ = w.Write(respBody)
		return
	}

	copyAllowedHeaders(w.Header(), resp.Header)
	if w.Header().Get("Content-Type") == "" && len(respBody) > 0 {
		w.Header().Set("Content-Type", contentTypeJSON)
	}
	w.WriteHeader(resp.StatusCode)
	if len(respBody) > 0 {
		_, _ = w.Write(respBody)
	}
}

func buildTargetURL(baseURL, path string, query url.Values) string {
	if path != "" && !strings.HasPrefix(path, "/") {
		path = "/" + path
	}
	target := baseURL + path
	if encoded := query.Encode(); encoded != "" {
		target += "?" + encoded
	}
	return target
}

func resolveRequestID(explicit string, w http.ResponseWriter, r *http.Request) string {
	if trimmed := strings.TrimSpace(explicit); trimmed != "" {
		return trimmed
	}
	if fromResp := strings.TrimSpace(w.Header().Get(headerRequestID)); fromResp != "" {
		return fromResp
	}
	return strings.TrimSpace(r.Header.Get(headerRequestID))
}

func copyAllowedHeaders(dst, src http.Header) {
	for _, key := range allowedResponseHeaders {
		if values := src.Values(key); len(values) > 0 {
			dst.Del(key)
			for _, v := range values {
				dst.Add(key, v)
			}
		}
	}
}

type uniformErrorEnvelope struct {
	Error *struct {
		Code    string `json:"code"`
		Message string `json:"message"`
	} `json:"error"`
}

func isUniformErrorJSON(body []byte) bool {
	if len(bytes.TrimSpace(body)) == 0 {
		return false
	}
	var env uniformErrorEnvelope
	if err := json.Unmarshal(body, &env); err != nil {
		return false
	}
	return env.Error != nil && strings.TrimSpace(env.Error.Code) != "" && strings.TrimSpace(env.Error.Message) != ""
}

func writeUnavailableError(w http.ResponseWriter, displayName string) {
	msg := fmt.Sprintf("El servicio %s no está disponible temporalmente. Intentá nuevamente.", displayName)
	payload, _ := json.Marshal(map[string]any{
		"error": map[string]string{
			"code":    codeUpstreamUnavailable,
			"message": msg,
		},
	})
	w.Header().Set("Content-Type", contentTypeJSON)
	w.WriteHeader(http.StatusServiceUnavailable)
	_, _ = w.Write(append(payload, '\n'))
}

func (c *Client) logDebug(msg string, args ...any) {
	if c.logger != nil {
		c.logger.Debug(msg, args...)
	}
}

func (c *Client) logWarn(msg string, args ...any) {
	if c.logger != nil {
		c.logger.Warn(msg, args...)
	}
}

func (c *Client) logError(msg string, args ...any) {
	if c.logger != nil {
		c.logger.Error(msg, args...)
	}
}
