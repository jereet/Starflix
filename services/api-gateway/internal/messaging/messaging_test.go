package messaging

import (
	"bytes"
	"context"
	"testing"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
)

func TestParseEnvelopeValidAndInvalid(t *testing.T) {
	t.Run("catalog.cleaned con data_version", func(t *testing.T) {
		raw := []byte(`{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-07T18:00:00Z","payload":{"status":"done","data_version":"run_42","run_id":"run_42"}}`)
		ev, err := ParseEnvelope(raw)
		if err != nil {
			t.Fatalf("error inesperado: %v", err)
		}
		if ev.Type != EventCatalogCleaned || ev.DataVersion != "run_42" {
			t.Errorf("evento parseado inesperado: %+v", ev)
		}
	})

	t.Run("recommendations.ready con dataVersion", func(t *testing.T) {
		raw := []byte(`{"version":1,"type":"recommendations.ready","occurredAt":"2026-12-07T18:05:00Z","payload":{"version":"rec-1","dataVersion":"run_42"}}`)
		ev, err := ParseEnvelope(raw)
		if err != nil {
			t.Fatalf("error inesperado: %v", err)
		}
		if ev.Type != EventRecommendationsReady || ev.DataVersion != "run_42" {
			t.Errorf("evento parseado inesperado: %+v", ev)
		}
	})

	t.Run("payload vacío deja DataVersion vacío", func(t *testing.T) {
		ev, err := ParseEnvelope([]byte(`{"version":1,"type":"recommendations.ready","payload":{}}`))
		if err != nil {
			t.Fatalf("error inesperado: %v", err)
		}
		if ev.DataVersion != "" {
			t.Errorf("DataVersion = %q, esperaba vacío", ev.DataVersion)
		}
	})

	invalidCases := []struct {
		name string
		raw  string
	}{
		{name: "JSON roto", raw: `{malformado`},
		{name: "versión no soportada", raw: `{"version":2,"type":"catalog.cleaned","payload":{}}`},
		{name: "tipo desconocido", raw: `{"version":1,"type":"interaction.created","payload":{}}`},
		{name: "payload no objeto", raw: `{"version":1,"type":"catalog.cleaned","payload":[1,2]}`},
	}
	for _, tc := range invalidCases {
		t.Run(tc.name, func(t *testing.T) {
			if _, err := ParseEnvelope([]byte(tc.raw)); err == nil {
				t.Fatalf("esperaba error para %s, obtuvo nil", tc.name)
			}
		})
	}
}

type fakeAcknowledger struct {
	acked   int
	nacked  int
	requeue bool
}

func (f *fakeAcknowledger) Ack(uint64, bool) error { f.acked++; return nil }
func (f *fakeAcknowledger) Nack(_ uint64, _ bool, requeue bool) error {
	f.nacked++
	f.requeue = requeue
	return nil
}
func (f *fakeAcknowledger) Reject(uint64, bool) error { return nil }

func TestHandleDeliveryAcksValidAndDiscardsInvalid(t *testing.T) {
	var received []Event
	sub := NewSubscriber(config.RabbitMQConfig{}, nil, func(ev Event) {
		received = append(received, ev)
	}, logger.New("debug", &bytes.Buffer{}))

	cases := []struct {
		name       string
		routingKey string
		body       string
		wantAck    bool
	}{
		{
			name:       "válido",
			routingKey: EventCatalogCleaned,
			body:       `{"version":1,"type":"catalog.cleaned","payload":{"data_version":"v1"}}`,
			wantAck:    true,
		},
		{
			name:       "malformado",
			routingKey: EventCatalogCleaned,
			body:       `{"version":99}`,
		},
		{
			name:       "tipo distinto de la routing key",
			routingKey: EventCatalogCleaned,
			body:       `{"version":1,"type":"recommendations.ready","payload":{}}`,
		},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			ack := &fakeAcknowledger{}
			before := len(received)
			sub.handleDelivery(tc.routingKey, amqp.Delivery{Acknowledger: ack, Body: []byte(tc.body)})

			if tc.wantAck {
				if ack.acked != 1 || ack.nacked != 0 {
					t.Fatalf("ack=%d nack=%d, esperaba ack", ack.acked, ack.nacked)
				}
				if len(received) != before+1 {
					t.Fatal("el handler no recibió el evento válido")
				}
				return
			}
			if ack.nacked != 1 || ack.requeue {
				t.Fatalf("esperaba nack sin reencolar, obtuvo nack=%d requeue=%v", ack.nacked, ack.requeue)
			}
			if len(received) != before {
				t.Fatal("el handler recibió un evento inválido")
			}
		})
	}
}

func TestSubscriberStartStopsWhileReconnecting(t *testing.T) {
	sub := NewSubscriber(config.RabbitMQConfig{
		URL:            "amqp://guest:guest@127.0.0.1:1/",
		Exchange:       "starflix.events",
		ReconnectDelay: 20 * time.Millisecond,
	}, []string{EventCatalogCleaned}, nil, nil)

	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() {
		sub.Start(ctx)
		close(done)
	}()

	time.Sleep(60 * time.Millisecond)
	if got := sub.Status(); got != StatusReconnecting {
		t.Errorf("Status() = %q, esperaba %q", got, StatusReconnecting)
	}
	cancel()

	select {
	case <-done:
	case <-time.After(2 * time.Second):
		t.Fatal("Start no terminó al cancelar ctx")
	}
}
