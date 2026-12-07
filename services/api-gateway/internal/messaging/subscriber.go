package messaging

import (
	"context"
	"log/slog"
	"strings"
	"sync"

	"starflix/api-gateway/internal/state"
)

const (
	StatusConnected    = "connected"
	StatusReconnecting = "reconnecting"
	StatusMock         = "mock"
)

const maxSeenMessageIDs = 1024

// EventSink recibe las transiciones de dominio derivadas de eventos RabbitMQ.
type EventSink interface {
	ApplyCatalogCleaned(ev state.CatalogCleanedEvent)
	ApplyRecommendationsReady(ev state.RecommendationsReadyEvent)
}

// Subscriber abstrae el ciclo de vida del consumidor de eventos (AMQP real o mock).
type Subscriber interface {
	Start(ctx context.Context)
	Status() string
}

// Dispatcher valida, deduplica por messageId y enruta sobres recibidos hacia el EventSink.
type Dispatcher struct {
	sink   EventSink
	logger *slog.Logger

	mu      sync.Mutex
	seen    map[string]struct{}
	seenOrd []string
}

// NewDispatcher crea un despachador idempotente sobre el sink de estado.
func NewDispatcher(sink EventSink, log *slog.Logger) *Dispatcher {
	return &Dispatcher{
		sink:   sink,
		logger: log,
		seen:   make(map[string]struct{}),
	}
}

// HandleMessage valida y aplica un mensaje crudo. Devuelve true si fue duplicado por messageId.
func (d *Dispatcher) HandleMessage(messageID string, body []byte) (bool, error) {
	ev, err := ParseEnvelope(body)
	if err != nil {
		return false, err
	}

	if id := strings.TrimSpace(messageID); id != "" {
		if d.isDuplicateAndMark(id) {
			if d.logger != nil {
				d.logger.Debug("evento duplicado ignorado por messageId", "message_id", id, "type", ev.Type)
			}
			return true, nil
		}
	}

	if d.sink == nil {
		return false, nil
	}

	switch ev.Type {
	case EventCatalogCleaned:
		d.sink.ApplyCatalogCleaned(state.CatalogCleanedEvent{
			OccurredAt:  ev.OccurredAt,
			DataVersion: ev.DataVersion,
			Status:      ev.Status,
		})
	case EventRecommendationsReady:
		d.sink.ApplyRecommendationsReady(state.RecommendationsReadyEvent{
			OccurredAt:  ev.OccurredAt,
			Version:     ev.Version,
			DataVersion: ev.DataVersion,
		})
	}

	if d.logger != nil {
		d.logger.Info("evento de ciclo de vida procesado", "type", ev.Type, "message_id", messageID)
	}
	return false, nil
}

func (d *Dispatcher) isDuplicateAndMark(id string) bool {
	d.mu.Lock()
	defer d.mu.Unlock()

	if _, exists := d.seen[id]; exists {
		return true
	}
	if len(d.seenOrd) >= maxSeenMessageIDs {
		oldest := d.seenOrd[0]
		d.seenOrd = d.seenOrd[1:]
		delete(d.seen, oldest)
	}
	d.seen[id] = struct{}{}
	d.seenOrd = append(d.seenOrd, id)
	return false
}

// MockSubscriber implementa Subscriber en memoria para RABBITMQ_MODE=mock y tests unitarios.
type MockSubscriber struct {
	dispatcher *Dispatcher
}

// NewMockSubscriber crea un suscriptor en memoria sin conexión a broker.
func NewMockSubscriber(sink EventSink, log *slog.Logger) *MockSubscriber {
	return &MockSubscriber{
		dispatcher: NewDispatcher(sink, log),
	}
}

// Start espera hasta la cancelación del contexto.
func (m *MockSubscriber) Start(ctx context.Context) {
	<-ctx.Done()
}

// Status reporta siempre "mock".
func (m *MockSubscriber) Status() string {
	return StatusMock
}

// EmitRaw inyecta un sobre JSON crudo en el despachador para simular eventos RabbitMQ en tests.
func (m *MockSubscriber) EmitRaw(messageID string, body []byte) (bool, error) {
	return m.dispatcher.HandleMessage(messageID, body)
}
