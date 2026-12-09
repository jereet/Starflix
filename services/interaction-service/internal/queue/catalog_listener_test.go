package queue

import (
	"context"
	"os"
	"sync"
	"testing"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"github.com/jereet/Starflix/services/interaction-service/internal/readiness"
)

type noopSource struct{}

func (noopSource) CurationStatus(context.Context) (string, error) { return "pending", nil }

func TestCatalogListenerReturnsWhenAlreadyReady(t *testing.T) {
	tracker := readiness.NewTracker(noopSource{}, testLogger())
	tracker.MarkReady("test")

	listener := NewCatalogListener("amqp://guest:guest@127.0.0.1:1/", tracker, testLogger())
	finished := make(chan struct{})
	go func() {
		listener.Run(context.Background())
		close(finished)
	}()

	select {
	case <-finished:
		listener.Wait()
	case <-time.After(time.Second):
		t.Fatal("Run did not return for an already ready tracker")
	}
}

func TestCatalogListenerStopsOnCancelWhileBrokerDown(t *testing.T) {
	tracker := readiness.NewTracker(noopSource{}, testLogger())
	listener := NewCatalogListener("amqp://guest:guest@127.0.0.1:1/", tracker, testLogger())

	ctx, cancel := context.WithCancel(context.Background())
	go listener.Run(ctx)
	time.Sleep(50 * time.Millisecond)
	cancel()

	done := make(chan struct{})
	go func() {
		listener.Wait()
		close(done)
	}()
	select {
	case <-done:
	case <-time.After(3 * time.Second):
		t.Fatal("Run did not stop after cancel")
	}
	if tracker.Ready() {
		t.Fatal("tracker became ready without event or systemState")
	}
}

// orderingSource publishes catalog.cleaned from inside CurationStatus. The
// event is only received if the temporary queue was already bound and consumed
// before systemState was read.
type orderingSource struct {
	t   *testing.T
	url string

	mu    sync.Mutex
	calls int
}

func (s *orderingSource) CurationStatus(context.Context) (string, error) {
	s.mu.Lock()
	s.calls++
	s.mu.Unlock()

	conn, err := amqp.Dial(s.url)
	if err != nil {
		s.t.Errorf("dial publisher: %v", err)
		return "pending", nil
	}
	defer conn.Close()
	ch, err := conn.Channel()
	if err != nil {
		s.t.Errorf("open publisher channel: %v", err)
		return "pending", nil
	}
	defer ch.Close()

	body := `{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-03T12:34:56Z","payload":{"status":"done","data_version":"run-it","run_id":"run-it","started_at":null,"finished_at":"2026-12-03T12:34:56Z","metrics":{}}}`
	if err := ch.PublishWithContext(context.Background(), ExchangeName, RoutingKeyCatalogCleaned, false, false, amqp.Publishing{
		ContentType: "application/json",
		MessageId:   "catalog.cleaned:run-it",
		Body:        []byte(body),
	}); err != nil {
		s.t.Errorf("publish catalog.cleaned: %v", err)
	}
	return "pending", nil
}

// TestCatalogListenerIntegration is skipped unless RABBITMQ_URL points to a broker.
func TestCatalogListenerIntegration(t *testing.T) {
	url := os.Getenv("RABBITMQ_URL")
	if url == "" {
		t.Skip("RABBITMQ_URL is not set")
	}

	source := &orderingSource{t: t, url: url}
	tracker := readiness.NewTracker(source, testLogger())
	listener := NewCatalogListener(url, tracker, testLogger())

	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	go listener.Run(ctx)

	select {
	case <-tracker.Done():
	case <-ctx.Done():
		t.Fatal("tracker did not become ready from catalog.cleaned")
	}

	listener.Wait()
	if ctx.Err() != nil {
		t.Fatal("listener did not stop after becoming ready")
	}
	source.mu.Lock()
	defer source.mu.Unlock()
	if source.calls != 1 {
		t.Errorf("systemState reads = %d, want 1", source.calls)
	}
}
