package messaging

import (
	"encoding/json"
	"fmt"
	"strings"
)

const (
	SupportedEnvelopeVersion  = 1
	EventCatalogCleaned       = "catalog.cleaned"
	EventRecommendationsReady = "recommendations.ready"
)

// Envelope representa el sobre JSON versionado definido en docs/arquitectura/contratos.md.
type Envelope struct {
	Version    int             `json:"version"`
	Type       string          `json:"type"`
	OccurredAt string          `json:"occurredAt"`
	Payload    json.RawMessage `json:"payload"`
}

// Event contiene el evento validado y los campos del payload que el gateway necesita.
type Event struct {
	Type string
	// DataVersion es la versión del catálogo saneado; vacío si el payload no la informa.
	DataVersion string
}

type eventPayloadFields struct {
	DataVersion    string `json:"dataVersion"`
	DataVersionAlt string `json:"data_version"`
}

// ParseEnvelope valida la versión, el tipo y el formato del sobre JSON recibido desde RabbitMQ.
// Acepta la versión de datos tanto en `data_version` (catalog.cleaned) como en `dataVersion`
// (recommendations.ready).
func ParseEnvelope(raw []byte) (Event, error) {
	var env Envelope
	if err := json.Unmarshal(raw, &env); err != nil {
		return Event{}, fmt.Errorf("JSON de evento inválido: %w", err)
	}

	if env.Version != SupportedEnvelopeVersion {
		return Event{}, fmt.Errorf("versión de sobre no soportada: %d", env.Version)
	}

	evType := strings.TrimSpace(env.Type)
	if evType != EventCatalogCleaned && evType != EventRecommendationsReady {
		return Event{}, fmt.Errorf("tipo de evento desconocido: %q", evType)
	}

	var fields eventPayloadFields
	if len(env.Payload) > 0 && string(env.Payload) != "null" {
		if err := json.Unmarshal(env.Payload, &fields); err != nil {
			return Event{}, fmt.Errorf("payload de evento inválido: %w", err)
		}
	}

	dataVersion := strings.TrimSpace(fields.DataVersion)
	if dataVersion == "" {
		dataVersion = strings.TrimSpace(fields.DataVersionAlt)
	}

	return Event{Type: evType, DataVersion: dataVersion}, nil
}
