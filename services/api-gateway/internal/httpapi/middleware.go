package httpapi

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"log/slog"
	"net/http"
	"runtime/debug"
	"strings"
	"time"
)

const (
	HeaderRequestID = "X-Request-Id"
	maxRequestIDLen = 128
)

type requestIDContextKey struct{}

// RequestIDFromContext extrae el identificador de solicitud inyectado por RequestIDMiddleware.
func RequestIDFromContext(ctx context.Context) string {
	if ctx == nil {
		return ""
	}
	id, _ := ctx.Value(requestIDContextKey{}).(string)
	return id
}

// RequestIDMiddleware preserva un X-Request-Id entrante válido o genera uno nuevo.
func RequestIDMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		reqID := sanitizeRequestID(r.Header.Get(HeaderRequestID))
		if reqID == "" {
			reqID = generateRequestID()
		}

		ctx := context.WithValue(r.Context(), requestIDContextKey{}, reqID)
		w.Header().Set(HeaderRequestID, reqID)
		next.ServeHTTP(w, r.WithContext(ctx))
	})
}

func sanitizeRequestID(raw string) string {
	trimmed := strings.TrimSpace(raw)
	if trimmed == "" || len(trimmed) > maxRequestIDLen {
		return ""
	}
	for i := 0; i < len(trimmed); i++ {
		c := trimmed[i]
		if c < 0x21 || c > 0x7e {
			return ""
		}
	}
	return trimmed
}

func generateRequestID() string {
	var b [16]byte
	if _, err := rand.Read(b[:]); err != nil {
		return hex.EncodeToString([]byte(time.Now().UTC().Format(time.RFC3339Nano)))
	}
	return hex.EncodeToString(b[:])
}

type responseRecorder struct {
	http.ResponseWriter
	status  int
	bytes   int
	written bool
}

func (rw *responseRecorder) WriteHeader(code int) {
	if rw.written {
		return
	}
	rw.status = code
	rw.written = true
	rw.ResponseWriter.WriteHeader(code)
}

func (rw *responseRecorder) Write(p []byte) (int, error) {
	if !rw.written {
		rw.WriteHeader(http.StatusOK)
	}
	n, err := rw.ResponseWriter.Write(p)
	rw.bytes += n
	return n, err
}

func (rw *responseRecorder) Unwrap() http.ResponseWriter {
	return rw.ResponseWriter
}

// RequestLoggerMiddleware registra cada solicitud HTTP en formato estructurado JSON.
func RequestLoggerMiddleware(log *slog.Logger) func(http.Handler) http.Handler {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			start := time.Now()
			rec := &responseRecorder{
				ResponseWriter: w,
				status:         http.StatusOK,
			}

			next.ServeHTTP(rec, r)

			if log == nil {
				return
			}

			durationMs := float64(time.Since(start).Microseconds()) / 1000.0
			attrs := []any{
				"request_id", RequestIDFromContext(r.Context()),
				"method", r.Method,
				"path", r.URL.Path,
				"status", rec.status,
				"bytes", rec.bytes,
				"duration_ms", durationMs,
				"remote_addr", r.RemoteAddr,
			}

			switch {
			case rec.status >= http.StatusInternalServerError:
				log.Error("request completada con error interno", attrs...)
			case rec.status >= http.StatusBadRequest:
				log.Warn("request rechazada", attrs...)
			case r.URL.Path == "/health":
				log.Debug("healthcheck respondido", attrs...)
			default:
				log.Info("request completada", attrs...)
			}
		})
	}
}

// RecovererMiddleware captura panics y responde 500 INTERNAL_ERROR sin filtrar detalles internos.
func RecovererMiddleware(log *slog.Logger) func(http.Handler) http.Handler {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			rec, ok := w.(*responseRecorder)
			if !ok {
				rec = &responseRecorder{ResponseWriter: w, status: http.StatusOK}
				w = rec
			}

			defer func() {
				if recovered := recover(); recovered != nil {
					if recovered == http.ErrAbortHandler {
						panic(recovered)
					}

					if log != nil {
						log.Error(
							"panic capturado en handler HTTP",
							"request_id", RequestIDFromContext(r.Context()),
							"method", r.Method,
							"path", r.URL.Path,
							"panic", recovered,
							"stack", string(debug.Stack()),
						)
					}

					if !rec.written {
						WriteError(
							rec,
							http.StatusInternalServerError,
							CodeInternalError,
							"Ocurrió un error interno inesperado.",
						)
					}
				}
			}()

			next.ServeHTTP(w, r)
		})
	}
}
