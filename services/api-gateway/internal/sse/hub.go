// Package sse implementa el canal de notificaciones Server-Sent Events del gateway:
// un hub en memoria que difunde eventos a todos los clientes conectados a GET /api/events.
package sse

import (
	"log/slog"
	"sync"
)

// clientBuffer es la cantidad de eventos pendientes por cliente antes de descartar.
// Los eventos son escasos (uno por fin de curación o de indexación), por lo que alcanza
// con un buffer chico.
const clientBuffer = 8

// Event es un evento SSE ya listo para serializar (`event: <Name>` / `data: <Data>`).
type Event struct {
	Name string
	Data []byte
}

// Hub mantiene en memoria los clientes SSE conectados y les difunde cada evento.
type Hub struct {
	logger *slog.Logger

	mu      sync.Mutex
	clients map[chan Event]struct{}
	closed  bool
}

// NewHub crea un hub vacío.
func NewHub(log *slog.Logger) *Hub {
	return &Hub{logger: log, clients: make(map[chan Event]struct{})}
}

// Subscribe registra un cliente y devuelve su canal de eventos junto con la función
// para darlo de baja. El canal se cierra al darse de baja o al cerrarse el hub.
func (h *Hub) Subscribe() (<-chan Event, func()) {
	ch := make(chan Event, clientBuffer)

	h.mu.Lock()
	if h.closed {
		h.mu.Unlock()
		close(ch)
		return ch, func() {}
	}
	h.clients[ch] = struct{}{}
	h.mu.Unlock()

	var once sync.Once
	return ch, func() {
		once.Do(func() {
			h.mu.Lock()
			defer h.mu.Unlock()
			if _, ok := h.clients[ch]; ok {
				delete(h.clients, ch)
				close(ch)
			}
		})
	}
}

// Broadcast envía el evento a todos los clientes conectados sin bloquear: si el buffer
// de un cliente está lleno, el evento se descarta para ese cliente.
func (h *Hub) Broadcast(ev Event) {
	h.mu.Lock()
	defer h.mu.Unlock()

	for ch := range h.clients {
		select {
		case ch <- ev:
		default:
			if h.logger != nil {
				h.logger.Warn("cliente SSE con buffer lleno, evento descartado", "event", ev.Name)
			}
		}
	}
}

// Clients devuelve la cantidad de clientes conectados.
func (h *Hub) Clients() int {
	h.mu.Lock()
	defer h.mu.Unlock()
	return len(h.clients)
}

// Close cierra todos los canales de clientes (lo que termina sus handlers) y rechaza
// suscripciones posteriores. Se invoca al apagar el gateway.
func (h *Hub) Close() {
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.closed {
		return
	}
	h.closed = true
	for ch := range h.clients {
		delete(h.clients, ch)
		close(ch)
	}
}
