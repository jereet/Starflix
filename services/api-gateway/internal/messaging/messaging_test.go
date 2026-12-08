package messaging

import (
	"bytes"
	"context"
	"testing"
	"time"

	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/state"
)

func TestParseEnvelopeValidAndInvalid(t *testing.T) {
	t.Run("catalog.cleaned válido", func(t *testing.T) {
		raw := []byte(`{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-07T18:00:00Z","payload":{"dataVersion":"v1","status":"done"}}`)
		ev, err := ParseEnvelope(raw)
		if err != nil {
			t.Fatalf("error inesperado: %v", err)
		}
		if ev.Type != EventCatalogCleaned || ev.DataVersion != "v1" || ev.Status != "done" {
			t.Errorf("evento parseado inesperado: %+v", ev)
		}
		if ev.OccurredAt.IsZero() {
			t.Error("esperaba OccurredAt parseado")
		}
	})

	t.Run("recommendations.ready válido con payload vacío", func(t *testing.T) {
		raw := []byte(`{"version":1,"type":"recommendations.ready","occurredAt":"2026-12-07T18:05:00Z","payload":{}}`)
		ev, err := ParseEnvelope(raw)
		if err != nil {
			t.Fatalf("error inesperado: %v", err)
		}
		if ev.Type != EventRecommendationsReady {
			t.Errorf("type = %q, esperaba %q", ev.Type, EventRecommendationsReady)
		}
	})

	invalidCases := []struct {
		name string
		raw  string
	}{
		{name: "JSON roto", raw: `{malformado`},
		{name: "versión no soportada", raw: `{"version":2,"type":"catalog.cleaned","occurredAt":"2026-12-07T18:00:00Z","payload":{}}`},
		{name: "tipo desconocido", raw: `{"version":1,"type":"interaction.created","occurredAt":"2026-12-07T18:00:00Z","payload":{}}`},
		{name: "occurredAt inválido", raw: `{"version":1,"type":"catalog.cleaned","occurredAt":"ayer","payload":{}}`},
		{name: "payload no objeto", raw: `{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-07T18:00:00Z","payload":[1,2]}`},
	}
	for _, tc := range invalidCases {
		t.Run(tc.name, func(t *testing.T) {
			if _, err := ParseEnvelope([]byte(tc.raw)); err == nil {
				t.Fatalf("esperaba error para %s, obtuvo nil", tc.name)
			}
		})
	}
}

func TestMockSubscriberTransitionsAndIdempotency(t *testing.T) {
	store := state.NewStore()
	sub := NewMockSubscriber(store, logger.New("debug", &bytes.Buffer{}))

	if sub.Status() != StatusMock {
		t.Fatalf("Status() = %q, esperaba %q", sub.Status(), StatusMock)
	}

	cleanedBody := []byte(`{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-07T18:00:00Z","payload":{"dataVersion":"v1"}}`)
	dup, err := sub.EmitRaw("msg-001", cleanedBody)
	if err != nil || dup {
		t.Fatalf("primer catalog.cleaned: dup=%v err=%v", dup, err)
	}
	if got := store.Snapshot().State; got != state.LifecycleIndexing {
		t.Fatalf("estado tras catalog.cleaned = %q, esperaba indexing", got)
	}

	// Reentrega con el mismo messageId -> marcada como duplicada sin error
	dup, err = sub.EmitRaw("msg-001", cleanedBody)
	if err != nil || !dup {
		t.Fatalf("reentrega de msg-001: esperaba dup=true err=nil, obtuvo dup=%v err=%v", dup, err)
	}

	readyBody := []byte(`{"version":1,"type":"recommendations.ready","occurredAt":"2026-12-07T18:01:00Z","payload":{"version":"rec-v1"}}`)
	dup, err = sub.EmitRaw("msg-002", readyBody)
	if err != nil || dup {
		t.Fatalf("recommendations.ready: dup=%v err=%v", dup, err)
	}

	snap := store.Snapshot()
	if snap.State != state.LifecycleReady || !snap.Features.Recommendations || !snap.Features.Interactions {
		t.Fatalf("snapshot tras ready inesperado: %+v", snap)
	}

	// Mensaje malformado devuelve error sin alterar el estado
	if _, err := sub.EmitRaw("msg-bad", []byte(`{"version":99}`)); err == nil {
		t.Fatal("esperaba error ante sobre malformado")
	}
	if store.Snapshot().State != state.LifecycleReady {
		t.Fatal("mensaje malformado alteró el estado previo")
	}
}

func TestMockSubscriberStartCancelsCleanly(t *testing.T) {
	sub := NewMockSubscriber(state.NewStore(), nil)
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() {
		sub.Start(ctx)
		close(done)
	}()

	cancel()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("MockSubscriber.Start no terminó al cancelar ctx")
	}
}
