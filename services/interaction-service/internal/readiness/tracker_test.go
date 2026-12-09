package readiness

import (
	"context"
	"errors"
	"io"
	"log/slog"
	"sync"
	"testing"
	"time"
)

type fakeSource struct {
	mu        sync.Mutex
	responses []response
	calls     int
}

type response struct {
	status string
	err    error
}

func (f *fakeSource) CurationStatus(context.Context) (string, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	idx := f.calls
	f.calls++
	if idx >= len(f.responses) {
		idx = len(f.responses) - 1
	}
	return f.responses[idx].status, f.responses[idx].err
}

func (f *fakeSource) callCount() int {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.calls
}

func newTestTracker(source StateSource) *Tracker {
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	return NewTracker(source, logger, WithBackoff(time.Millisecond, 4*time.Millisecond))
}

func TestTrackerStartsNotReady(t *testing.T) {
	tracker := newTestTracker(&fakeSource{})
	if tracker.Ready() {
		t.Fatal("Ready() = true, want false")
	}
	select {
	case <-tracker.Done():
		t.Fatal("Done() closed before ready")
	default:
	}
}

func TestMarkReadyIsIdempotentAndOneWay(t *testing.T) {
	tracker := newTestTracker(&fakeSource{})

	if !tracker.MarkReady("test") {
		t.Fatal("first MarkReady() = false, want true")
	}
	if tracker.MarkReady("test") {
		t.Fatal("second MarkReady() = true, want false")
	}
	if !tracker.Ready() {
		t.Fatal("Ready() = false after MarkReady")
	}
	select {
	case <-tracker.Done():
	default:
		t.Fatal("Done() not closed after MarkReady")
	}
}

func TestHandleCatalogCleaned(t *testing.T) {
	tests := []struct {
		name      string
		body      string
		wantReady bool
	}{
		{
			name:      "valid done event",
			body:      `{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-03T12:34:56Z","payload":{"status":"done","data_version":"run-1","run_id":"run-1","started_at":null,"finished_at":"2026-12-03T12:34:56Z","metrics":{}}}`,
			wantReady: true,
		},
		{name: "malformed json", body: `{"version":`},
		{name: "wrong version", body: `{"version":2,"type":"catalog.cleaned","payload":{"status":"done"}}`},
		{name: "wrong type", body: `{"version":1,"type":"recommendations.ready","payload":{"status":"done"}}`},
		{name: "status not done", body: `{"version":1,"type":"catalog.cleaned","payload":{"status":"degraded"}}`},
		{name: "missing payload", body: `{"version":1,"type":"catalog.cleaned"}`},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			tracker := newTestTracker(&fakeSource{})
			got := tracker.HandleCatalogCleaned([]byte(test.body))
			if got != test.wantReady || tracker.Ready() != test.wantReady {
				t.Fatalf("HandleCatalogCleaned() = %v, Ready() = %v, want %v", got, tracker.Ready(), test.wantReady)
			}
		})
	}
}

func TestSyncFromStateDone(t *testing.T) {
	source := &fakeSource{responses: []response{{status: "done"}}}
	tracker := newTestTracker(source)

	tracker.SyncFromState(context.Background())

	if !tracker.Ready() {
		t.Fatal("Ready() = false, want true")
	}
	if source.callCount() != 1 {
		t.Errorf("calls = %d, want 1", source.callCount())
	}
}

func TestSyncFromStateNotDoneWaitsForEvent(t *testing.T) {
	for _, status := range []string{"pending", "running", "degraded"} {
		t.Run(status, func(t *testing.T) {
			source := &fakeSource{responses: []response{{status: status}}}
			tracker := newTestTracker(source)

			tracker.SyncFromState(context.Background())

			if tracker.Ready() {
				t.Fatal("Ready() = true, want false")
			}
			if source.callCount() != 1 {
				t.Errorf("calls = %d, want 1 (no polling while subscribed)", source.callCount())
			}
		})
	}
}

func TestSyncFromStateRetriesWithBackoff(t *testing.T) {
	source := &fakeSource{responses: []response{
		{err: errors.New("down")},
		{err: errors.New("down")},
		{status: "done"},
	}}
	tracker := newTestTracker(source)

	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	tracker.SyncFromState(ctx)

	if !tracker.Ready() {
		t.Fatal("Ready() = false, want true after retries")
	}
	if source.callCount() != 3 {
		t.Errorf("calls = %d, want 3", source.callCount())
	}
}

func TestSyncFromStateStopsOnCancel(t *testing.T) {
	source := &fakeSource{responses: []response{{err: errors.New("down")}}}
	tracker := newTestTracker(source)

	ctx, cancel := context.WithCancel(context.Background())
	finished := make(chan struct{})
	go func() {
		tracker.SyncFromState(ctx)
		close(finished)
	}()

	time.Sleep(10 * time.Millisecond)
	cancel()

	select {
	case <-finished:
	case <-time.After(time.Second):
		t.Fatal("SyncFromState did not stop after cancel")
	}
	if tracker.Ready() {
		t.Fatal("Ready() = true, want false")
	}
}

func TestSyncFromStateStopsWhenEventArrives(t *testing.T) {
	source := &fakeSource{responses: []response{{err: errors.New("down")}}}
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	tracker := NewTracker(source, logger, WithBackoff(time.Hour, time.Hour))

	finished := make(chan struct{})
	go func() {
		tracker.SyncFromState(context.Background())
		close(finished)
	}()

	time.Sleep(10 * time.Millisecond)
	tracker.HandleCatalogCleaned([]byte(`{"version":1,"type":"catalog.cleaned","payload":{"status":"done"}}`))

	select {
	case <-finished:
	case <-time.After(time.Second):
		t.Fatal("SyncFromState kept waiting after the service became ready")
	}
}

func TestSyncFromStateSkipsWhenAlreadyReady(t *testing.T) {
	source := &fakeSource{responses: []response{{status: "done"}}}
	tracker := newTestTracker(source)
	tracker.MarkReady("test")

	tracker.SyncFromState(context.Background())

	if source.callCount() != 0 {
		t.Errorf("calls = %d, want 0", source.callCount())
	}
}
