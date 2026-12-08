package sse

import (
	"bufio"
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"starflix/api-gateway/internal/messaging"
)

func waitFor(t *testing.T, desc string, cond func() bool) {
	t.Helper()
	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		if cond() {
			return
		}
		time.Sleep(5 * time.Millisecond)
	}
	t.Fatalf("timeout esperando: %s", desc)
}

func TestHubBroadcastReachesAllClients(t *testing.T) {
	hub := NewHub(nil)
	a, unsubA := hub.Subscribe()
	b, unsubB := hub.Subscribe()
	defer unsubA()
	defer unsubB()

	ev := Event{Name: "x", Data: []byte(`{}`)}
	hub.Broadcast(ev)

	for i, ch := range []<-chan Event{a, b} {
		select {
		case got := <-ch:
			if got.Name != "x" {
				t.Errorf("cliente %d recibió %q", i, got.Name)
			}
		case <-time.After(time.Second):
			t.Fatalf("cliente %d no recibió el evento", i)
		}
	}
}

func TestHubUnsubscribeAndClose(t *testing.T) {
	hub := NewHub(nil)
	a, unsubA := hub.Subscribe()
	b, _ := hub.Subscribe()
	if hub.Clients() != 2 {
		t.Fatalf("Clients() = %d, esperaba 2", hub.Clients())
	}

	unsubA()
	unsubA() // idempotente
	if _, ok := <-a; ok {
		t.Fatal("el canal del cliente dado de baja debería estar cerrado")
	}
	if hub.Clients() != 1 {
		t.Fatalf("Clients() = %d, esperaba 1", hub.Clients())
	}

	hub.Broadcast(Event{Name: "solo-b"})
	if got := <-b; got.Name != "solo-b" {
		t.Fatalf("b recibió %q", got.Name)
	}

	hub.Close()
	if _, ok := <-b; ok {
		t.Fatal("Close debería cerrar los canales de todos los clientes")
	}
	c, unsubC := hub.Subscribe()
	defer unsubC()
	if _, ok := <-c; ok {
		t.Fatal("una suscripción posterior a Close debería recibir un canal cerrado")
	}
}

func TestHubBroadcastDoesNotBlockOnSlowClient(t *testing.T) {
	hub := NewHub(nil)
	_, unsub := hub.Subscribe()
	defer unsub()

	done := make(chan struct{})
	go func() {
		for i := 0; i < clientBuffer*3; i++ {
			hub.Broadcast(Event{Name: "x"})
		}
		close(done)
	}()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("Broadcast se bloqueó con un cliente que no consume")
	}
}

func TestFromMessageMapping(t *testing.T) {
	cases := []struct {
		in       messaging.Event
		wantName string
		wantData string
	}{
		{
			in:       messaging.Event{Type: messaging.EventCatalogCleaned, DataVersion: "run_1"},
			wantName: EventInteractionsAvailable,
			wantData: `{"dataVersion":"run_1"}`,
		},
		{
			in:       messaging.Event{Type: messaging.EventRecommendationsReady, DataVersion: "run_1"},
			wantName: EventRecommendationsAvailable,
			wantData: `{"dataVersion":"run_1"}`,
		},
		{
			in:       messaging.Event{Type: messaging.EventRecommendationsReady},
			wantName: EventRecommendationsAvailable,
			wantData: `{"dataVersion":null}`,
		},
	}
	for _, tc := range cases {
		got, ok := FromMessage(tc.in)
		if !ok || got.Name != tc.wantName || string(got.Data) != tc.wantData {
			t.Errorf("FromMessage(%+v) = (%q, %s, %v), esperaba (%q, %s)", tc.in, got.Name, got.Data, ok, tc.wantName, tc.wantData)
		}
	}

	if _, ok := FromMessage(messaging.Event{Type: "otro"}); ok {
		t.Error("un tipo desconocido no debería mapearse")
	}
}

func TestHandlerWritesHeadersPreambleAndEvents(t *testing.T) {
	hub := NewHub(nil)
	rec := httptest.NewRecorder()
	req := httptest.NewRequest(http.MethodGet, "/api/events", nil)

	done := make(chan struct{})
	go func() {
		Handler(hub, time.Hour, nil).ServeHTTP(rec, req)
		close(done)
	}()

	waitFor(t, "cliente suscripto", func() bool { return hub.Clients() == 1 })
	ev, _ := FromMessage(messaging.Event{Type: messaging.EventCatalogCleaned, DataVersion: "run_7"})
	hub.Broadcast(ev)
	hub.Close() // los eventos en buffer se entregan antes de que el handler vea el cierre

	select {
	case <-done:
	case <-time.After(2 * time.Second):
		t.Fatal("el handler no terminó al cerrarse el hub")
	}

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, esperaba 200", rec.Code)
	}
	wantHeaders := map[string]string{
		"Content-Type":      "text/event-stream; charset=utf-8",
		"Cache-Control":     "no-cache",
		"X-Accel-Buffering": "no",
	}
	for k, v := range wantHeaders {
		if got := rec.Header().Get(k); got != v {
			t.Errorf("%s = %q, esperaba %q", k, got, v)
		}
	}
	if !rec.Flushed {
		t.Error("esperaba flush del stream")
	}

	body := rec.Body.String()
	if !strings.HasPrefix(body, "retry: 5000\n: ") {
		t.Errorf("el stream debería empezar con retry y un comentario, obtuvo %q", body)
	}
	wantEvent := "event: interactions.available\ndata: {\"dataVersion\":\"run_7\"}\n\n"
	if !strings.Contains(body, wantEvent) {
		t.Errorf("stream sin el evento esperado %q:\n%s", wantEvent, body)
	}
	if hub.Clients() != 0 {
		t.Errorf("Clients() = %d tras terminar, esperaba 0", hub.Clients())
	}
}

func TestHandlerReturnsWhenClientDisconnects(t *testing.T) {
	hub := NewHub(nil)
	ctx, cancel := context.WithCancel(context.Background())
	req := httptest.NewRequest(http.MethodGet, "/api/events", nil).WithContext(ctx)

	done := make(chan struct{})
	go func() {
		Handler(hub, time.Hour, nil).ServeHTTP(httptest.NewRecorder(), req)
		close(done)
	}()

	waitFor(t, "cliente suscripto", func() bool { return hub.Clients() == 1 })
	cancel()

	select {
	case <-done:
	case <-time.After(2 * time.Second):
		t.Fatal("el handler no terminó al desconectarse el cliente")
	}
	if hub.Clients() != 0 {
		t.Errorf("Clients() = %d, esperaba 0 tras la desconexión", hub.Clients())
	}
}

// TestHandlerOverRealServer verifica, sobre un http.Server real con timeouts cortos, que el
// stream sobrevive a ReadTimeout/WriteTimeout, envía keep-alives y se cierra en Shutdown.
func TestHandlerOverRealServer(t *testing.T) {
	hub := NewHub(nil)
	srv := httptest.NewUnstartedServer(Handler(hub, 50*time.Millisecond, nil))
	srv.Config.ReadTimeout = 100 * time.Millisecond
	srv.Config.WriteTimeout = 100 * time.Millisecond
	srv.Config.RegisterOnShutdown(hub.Close)
	srv.Start()
	defer srv.Close()

	resp, err := http.Get(srv.URL)
	if err != nil {
		t.Fatalf("GET: %v", err)
	}
	defer resp.Body.Close()
	if ct := resp.Header.Get("Content-Type"); !strings.HasPrefix(ct, "text/event-stream") {
		t.Fatalf("Content-Type = %q", ct)
	}

	lines := make(chan string, 64)
	go func() {
		sc := bufio.NewScanner(resp.Body)
		for sc.Scan() {
			lines <- sc.Text()
		}
		close(lines)
	}()

	expect := func(want string) {
		t.Helper()
		timeout := time.After(2 * time.Second)
		for {
			select {
			case line, ok := <-lines:
				if !ok {
					t.Fatalf("stream cerrado antes de recibir %q", want)
				}
				if line == want {
					return
				}
			case <-timeout:
				t.Fatalf("no se recibió %q", want)
			}
		}
	}

	expect(": ping")
	time.Sleep(300 * time.Millisecond) // superar ReadTimeout y WriteTimeout del servidor

	ev, _ := FromMessage(messaging.Event{Type: messaging.EventRecommendationsReady})
	hub.Broadcast(ev)
	expect("event: recommendations.available")
	expect(`data: {"dataVersion":null}`)

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	if err := srv.Config.Shutdown(shutdownCtx); err != nil {
		t.Fatalf("Shutdown con un stream abierto devolvió error: %v", err)
	}
}
