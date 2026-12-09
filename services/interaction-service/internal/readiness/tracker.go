// Package readiness mantiene el estado operativo propio de interaction-service.
//
// El servicio habilita las interacciones cuando la curación del catálogo
// terminó. Se entera por el evento catalog.cleaned (cola temporal exclusiva)
// o, en arranques en caliente, leyendo systemState en Repository. Una vez
// habilitado no vuelve atrás.
package readiness

import (
	"context"
	"encoding/json"
	"log/slog"
	"sync"
	"sync/atomic"
	"time"
)

const (
	// EventCatalogCleaned es el tipo/routing key del evento de fin de curación.
	EventCatalogCleaned = "catalog.cleaned"
	// CurationDone es el estado de curación que habilita las interacciones.
	CurationDone = "done"

	envelopeVersion = 1

	defaultInitialBackoff = time.Second
	defaultMaxBackoff     = 30 * time.Second
)

// StateSource lee el estado de curación persistido en Repository.
type StateSource interface {
	CurationStatus(ctx context.Context) (string, error)
}

// Tracker expone un flag atómico Ready que solo transiciona de false a true.
type Tracker struct {
	ready atomic.Bool
	once  sync.Once
	done  chan struct{}

	source         StateSource
	log            *slog.Logger
	initialBackoff time.Duration
	maxBackoff     time.Duration
}

// Option personaliza el Tracker (principalmente para tests).
type Option func(*Tracker)

// WithBackoff ajusta el backoff de reintento de la lectura de systemState.
func WithBackoff(initial, max time.Duration) Option {
	return func(t *Tracker) {
		t.initialBackoff = initial
		t.maxBackoff = max
	}
}

// NewTracker construye un Tracker no habilitado.
func NewTracker(source StateSource, log *slog.Logger, opts ...Option) *Tracker {
	if log == nil {
		log = slog.Default()
	}
	tracker := &Tracker{
		done:           make(chan struct{}),
		source:         source,
		log:            log,
		initialBackoff: defaultInitialBackoff,
		maxBackoff:     defaultMaxBackoff,
	}
	for _, opt := range opts {
		opt(tracker)
	}
	return tracker
}

// Ready informa si el servicio ya acepta interacciones.
func (t *Tracker) Ready() bool {
	return t.ready.Load()
}

// Done se cierra cuando el servicio queda habilitado.
func (t *Tracker) Done() <-chan struct{} {
	return t.done
}

// MarkReady habilita el servicio. Es idempotente; devuelve true solo en la transición.
func (t *Tracker) MarkReady(reason string) bool {
	transitioned := false
	t.once.Do(func() {
		t.ready.Store(true)
		close(t.done)
		transitioned = true
		t.log.Info("interactions enabled", "reason", reason)
	})
	return transitioned
}

type catalogCleanedEnvelope struct {
	Version int    `json:"version"`
	Type    string `json:"type"`
	Payload struct {
		Status string `json:"status"`
	} `json:"payload"`
}

// HandleCatalogCleaned procesa el cuerpo de un evento catalog.cleaned.
// Habilita el servicio si es un sobre v1 válido con payload.status "done".
func (t *Tracker) HandleCatalogCleaned(body []byte) bool {
	var envelope catalogCleanedEnvelope
	if err := json.Unmarshal(body, &envelope); err != nil {
		t.log.Warn("ignoring malformed catalog.cleaned event", "error", err.Error())
		return false
	}
	if envelope.Version != envelopeVersion || envelope.Type != EventCatalogCleaned {
		t.log.Warn("ignoring unexpected catalog event",
			"version", envelope.Version,
			"type", envelope.Type,
		)
		return false
	}
	if envelope.Payload.Status != CurationDone {
		t.log.Warn("ignoring catalog.cleaned event without done status", "status", envelope.Payload.Status)
		return false
	}
	t.MarkReady("catalog.cleaned event")
	return true
}

// SyncFromState consulta systemState en Repository hasta habilitar el servicio,
// hasta que ctx se cancele o hasta confirmar un estado distinto de "done".
// Ante errores reintenta con backoff exponencial.
func (t *Tracker) SyncFromState(ctx context.Context) {
	backoff := t.initialBackoff
	for {
		if t.Ready() || ctx.Err() != nil {
			return
		}

		status, err := t.source.CurationStatus(ctx)
		if err == nil {
			if status == CurationDone {
				t.MarkReady("repository systemState")
			} else {
				t.log.Info("catalog curation not finished, waiting for catalog.cleaned", "status", status)
			}
			return
		}
		if ctx.Err() != nil {
			return
		}

		t.log.Warn("system state lookup failed", "error", err.Error(), "retry_in", backoff.String())
		timer := time.NewTimer(backoff)
		select {
		case <-ctx.Done():
			timer.Stop()
			return
		case <-t.done:
			timer.Stop()
			return
		case <-timer.C:
		}
		backoff *= 2
		if backoff > t.maxBackoff {
			backoff = t.maxBackoff
		}
	}
}
