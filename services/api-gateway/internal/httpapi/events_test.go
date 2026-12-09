package httpapi

import (
	"bufio"
	"bytes"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/messaging"
	"starflix/api-gateway/internal/sse"
)

// TestEventsRouteThroughMiddlewares verifica que GET /api/events funcione detrás de los
// middlewares globales (que envuelven el ResponseWriter) en un servidor con timeouts cortos.
func TestEventsRouteThroughMiddlewares(t *testing.T) {
	hub := sse.NewHub(nil)
	router := NewRouter(RouterDeps{
		Logger:         logger.New("error", &bytes.Buffer{}),
		RabbitMQStatus: func() string { return "connected" },
		Events:         sse.Handler(hub, time.Hour, nil),
	})

	srv := httptest.NewUnstartedServer(router)
	srv.Config.ReadTimeout = 100 * time.Millisecond
	srv.Config.WriteTimeout = 100 * time.Millisecond
	srv.Start()
	defer srv.Close()
	defer hub.Close()

	resp, err := http.Get(srv.URL + "/api/events")
	if err != nil {
		t.Fatalf("GET /api/events: %v", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		t.Fatalf("status = %d, esperaba 200", resp.StatusCode)
	}
	if ct := resp.Header.Get("Content-Type"); !strings.HasPrefix(ct, "text/event-stream") {
		t.Errorf("Content-Type = %q, esperaba text/event-stream", ct)
	}
	if resp.Header.Get("Cache-Control") != "no-cache" || resp.Header.Get("X-Accel-Buffering") != "no" {
		t.Errorf("headers SSE inesperados: %v", resp.Header)
	}
	if resp.Header.Get(HeaderRequestID) == "" {
		t.Errorf("falta header %s", HeaderRequestID)
	}

	reader := bufio.NewReader(resp.Body)
	line, err := reader.ReadString('\n')
	if err != nil || line != "retry: 5000\n" {
		t.Fatalf("primera línea = %q (err %v), esperaba retry: 5000", line, err)
	}

	time.Sleep(300 * time.Millisecond) // superar los timeouts del servidor
	ev, _ := sse.FromMessage(messaging.Event{Type: messaging.EventCatalogCleaned, DataVersion: "run_9"})
	hub.Broadcast(ev)

	want := []string{"event: interactions.available\n", "data: {\"dataVersion\":\"run_9\"}\n"}
	deadline := time.Now().Add(2 * time.Second)
	for len(want) > 0 && time.Now().Before(deadline) {
		line, err := reader.ReadString('\n')
		if err != nil {
			t.Fatalf("stream interrumpido esperando %q: %v", want[0], err)
		}
		if line == want[0] {
			want = want[1:]
		}
	}
	if len(want) > 0 {
		t.Fatalf("no se recibieron las líneas %q", want)
	}
}
