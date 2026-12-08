package consumer

import (
	"context"
	"encoding/json"
	"io"
	"log/slog"
	"os"
	"sync"
	"testing"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"github.com/jereet/Starflix/services/interaction-worker/internal/event"
	"github.com/jereet/Starflix/services/interaction-worker/internal/repository"
)

type fakeAcker struct {
	mu       sync.Mutex
	acked    int
	nacked   int
	requeued bool
}

func (a *fakeAcker) Ack(_ uint64, _ bool) error {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.acked++
	return nil
}

func (a *fakeAcker) Nack(_ uint64, _ bool, requeue bool) error {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.nacked++
	a.requeued = requeue
	return nil
}

func (a *fakeAcker) Reject(_ uint64, _ bool) error {
	return nil
}

func (a *fakeAcker) counts() (int, int, bool) {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.acked, a.nacked, a.requeued
}

type fakePersister struct {
	calls int
	err   error
}

func (f *fakePersister) UpsertReview(_ context.Context, _ repository.UpsertReviewInput) (repository.Review, error) {
	f.calls++
	if f.err != nil {
		return repository.Review{}, f.err
	}
	return repository.Review{ID: "rev_1"}, nil
}

func testLogger() *slog.Logger {
	return slog.New(slog.NewTextHandler(io.Discard, nil))
}

func testManager(persister Persister) *Manager {
	return NewManager(
		"amqp://guest:guest@localhost:5672/",
		persister,
		1,
		1,
		time.Millisecond,
		5*time.Millisecond,
		testLogger(),
	)
}

func validBody(t *testing.T) []byte {
	t.Helper()
	comment := "Muy buena"
	body, err := json.Marshal(event.Envelope{
		Version:    event.Version,
		Type:       event.TypeCreated,
		OccurredAt: "2026-12-03T12:34:56Z",
		Payload: event.Payload{
			InteractionID: "int_test",
			UserID:        "usr_0001",
			MovieID:       "507f1f77bcf86cd799439011",
			Rating:        4,
			Comment:       &comment,
			CreatedAt:     "2026-12-03T12:34:56Z",
		},
	})
	if err != nil {
		t.Fatalf("marshal body: %v", err)
	}
	return body
}

func delivery(acker *fakeAcker, body []byte) amqp.Delivery {
	return amqp.Delivery{
		Acknowledger: acker,
		DeliveryTag:  1,
		MessageId:    "int_test",
		Body:         body,
	}
}

func TestHandlePersistsAndAcks(t *testing.T) {
	acker := &fakeAcker{}
	persister := &fakePersister{}
	manager := testManager(persister)

	manager.handle(context.Background(), delivery(acker, validBody(t)))

	acked, nacked, _ := acker.counts()
	if acked != 1 || nacked != 0 {
		t.Errorf("ack/nack = %d/%d, want 1/0", acked, nacked)
	}
	if persister.calls != 1 {
		t.Errorf("repository calls = %d, want 1", persister.calls)
	}
}

func TestHandleDiscardsInvalidMessage(t *testing.T) {
	acker := &fakeAcker{}
	persister := &fakePersister{}
	manager := testManager(persister)

	manager.handle(context.Background(), delivery(acker, []byte("{not json")))

	acked, nacked, _ := acker.counts()
	if acked != 1 || nacked != 0 {
		t.Errorf("ack/nack = %d/%d, want 1/0", acked, nacked)
	}
	if persister.calls != 0 {
		t.Errorf("repository calls = %d, want 0", persister.calls)
	}
}

func TestHandleDiscardsPermanentFailure(t *testing.T) {
	acker := &fakeAcker{}
	persister := &fakePersister{err: repository.ErrPermanent}
	manager := testManager(persister)

	manager.handle(context.Background(), delivery(acker, validBody(t)))

	acked, nacked, _ := acker.counts()
	if acked != 1 || nacked != 0 {
		t.Errorf("ack/nack = %d/%d, want 1/0", acked, nacked)
	}
	if manager.attempts["int_test"] != 0 {
		t.Errorf("attempts = %d, want reset", manager.attempts["int_test"])
	}
}

func TestHandleRequeuesTransientFailure(t *testing.T) {
	acker := &fakeAcker{}
	persister := &fakePersister{err: repository.ErrTransient}
	manager := testManager(persister)

	manager.handle(context.Background(), delivery(acker, validBody(t)))

	acked, nacked, requeued := acker.counts()
	if acked != 0 || nacked != 1 {
		t.Errorf("ack/nack = %d/%d, want 0/1", acked, nacked)
	}
	if !requeued {
		t.Error("Nack requeue = false, want true")
	}
	if manager.attempts["int_test"] != 1 {
		t.Errorf("attempts = %d, want 1", manager.attempts["int_test"])
	}
}

func TestHandleStopsWithoutAckOnCanceledContext(t *testing.T) {
	acker := &fakeAcker{}
	persister := &fakePersister{err: repository.ErrTransient}
	manager := testManager(persister)

	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	manager.handle(ctx, delivery(acker, validBody(t)))

	acked, nacked, _ := acker.counts()
	if acked != 0 || nacked != 0 {
		t.Errorf("ack/nack = %d/%d, want 0/0", acked, nacked)
	}
}

func TestDelayForCapsAtMaximum(t *testing.T) {
	manager := testManager(&fakePersister{})

	tests := []struct {
		attempt int
		want    time.Duration
	}{
		{attempt: 1, want: time.Millisecond},
		{attempt: 2, want: 2 * time.Millisecond},
		{attempt: 3, want: 4 * time.Millisecond},
		{attempt: 4, want: 5 * time.Millisecond},
		{attempt: 100, want: 5 * time.Millisecond},
	}

	for _, test := range tests {
		if got := manager.delayFor(test.attempt); got != test.want {
			t.Errorf("delayFor(%d) = %v, want %v", test.attempt, got, test.want)
		}
	}
}

// TestTopologyIntegration is skipped unless RABBITMQ_URL points to a broker.
func TestTopologyIntegration(t *testing.T) {
	url := os.Getenv("RABBITMQ_URL")
	if url == "" {
		t.Skip("RABBITMQ_URL is not set")
	}

	conn, err := amqp.Dial(url)
	if err != nil {
		t.Fatalf("dial: %v", err)
	}
	defer conn.Close()

	channel, err := conn.Channel()
	if err != nil {
		t.Fatalf("open channel: %v", err)
	}
	defer channel.Close()

	manager := testManager(&fakePersister{})
	if err := manager.declareTopology(channel); err != nil {
		t.Fatalf("declareTopology() error = %v", err)
	}

	queue, err := channel.QueueDeclarePassive(QueueName, true, false, false, false, nil)
	if err != nil {
		t.Fatalf("queue %q is not declared: %v", QueueName, err)
	}
	if queue.Name != QueueName {
		t.Errorf("queue name = %q, want %q", queue.Name, QueueName)
	}
}
