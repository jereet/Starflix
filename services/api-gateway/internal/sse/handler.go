package sse

import (
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"time"
)

const (
	// DefaultKeepAlive es el intervalo entre comentarios `: ping` que mantienen viva la conexión
	// a través de proxies intermedios (Nginx) con timeouts de inactividad.
	DefaultKeepAlive = 25 * time.Second
	// RetryMs es el tiempo de reconexión sugerido al EventSource del navegador.
	RetryMs = 5000

	ping = ": ping\n\n"
)

var preamble = fmt.Sprintf("retry: %d\n: conectado a las notificaciones de Starflix\n\n", RetryMs)

// Handler devuelve el handler de GET /api/events. Mantiene la conexión abierta mientras el
// cliente siga conectado y el hub no se cierre, y escribe cada evento con flush inmediato.
func Handler(hub *Hub, keepAlive time.Duration, log *slog.Logger) http.HandlerFunc {
	if keepAlive <= 0 {
		keepAlive = DefaultKeepAlive
	}

	return func(w http.ResponseWriter, r *http.Request) {
		rc := http.NewResponseController(w)

		// La conexión es de larga duración: se anulan los deadlines del servidor solo para
		// este handler. Sin anular el de lectura, el lector en segundo plano de net/http
		// cancelaría el contexto de la request al vencer ReadTimeout.
		if err := rc.SetWriteDeadline(time.Time{}); err != nil && !errors.Is(err, http.ErrNotSupported) {
			logWarn(log, "no se pudo anular el write deadline del stream SSE", err)
		}
		if err := rc.SetReadDeadline(time.Time{}); err != nil && !errors.Is(err, http.ErrNotSupported) {
			logWarn(log, "no se pudo anular el read deadline del stream SSE", err)
		}

		events, unsubscribe := hub.Subscribe()
		defer unsubscribe()

		h := w.Header()
		h.Set("Content-Type", "text/event-stream; charset=utf-8")
		h.Set("Cache-Control", "no-cache")
		h.Set("X-Accel-Buffering", "no")
		w.WriteHeader(http.StatusOK)

		if !write(w, rc, preamble) {
			return
		}

		ticker := time.NewTicker(keepAlive)
		defer ticker.Stop()

		for {
			select {
			case <-r.Context().Done():
				return
			case ev, ok := <-events:
				if !ok {
					return // hub cerrado: el gateway se está apagando
				}
				if !write(w, rc, Format(ev)) {
					return
				}
			case <-ticker.C:
				if !write(w, rc, ping) {
					return
				}
			}
		}
	}
}

// Format serializa un evento en el formato de texto de SSE.
func Format(ev Event) string {
	return fmt.Sprintf("event: %s\ndata: %s\n\n", ev.Name, ev.Data)
}

func write(w http.ResponseWriter, rc *http.ResponseController, chunk string) bool {
	if _, err := w.Write([]byte(chunk)); err != nil {
		return false
	}
	return rc.Flush() == nil
}

func logWarn(log *slog.Logger, msg string, err error) {
	if log != nil {
		log.Warn(msg, "error", err.Error())
	}
}
