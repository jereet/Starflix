package messaging

import (
	"encoding/json"
	"fmt"
	"strings"
	"time"
)

const (
	SupportedEnvelopeVersion  = 1
	EventCatalogCleaned       = "catalog.cleaned"
	EventRecommendationsReady = "recommendations.ready"
	QueueCatalogCleaned       = "catalog.cleaned"
	QueueRecommendationsReady = "recommendations.ready"
)

// Envelope representa el sobre JSON versionado definido en docs/arquitectura/contratos.md.
type Envelope struct {
	Version    int             `json:"version"`
	Type       string          `json:"type"`
	OccurredAt string          `json:"occurredAt"`
	Payload    json.RawMessage `json:"payload"`
}

// ParsedEvent contiene el evento validado y sus campos relevantes extraídos del payload.
type ParsedEvent struct {
	Type        string
	OccurredAt  time.Time
	DataVersion string
	Version     string
	Status      string
}

type eventPayloadFields struct {
	DataVersion    string `json:"dataVersion"`
	DataVersionAlt string `json:"data_version"`
	Version        string `json:"version"`
	Status         string `json:"status"`
}

// ParseEnvelope valida la versión, tipo y formato del sobre JSON recibido desde RabbitMQ.
func ParseEnvelope(raw []byte) (ParsedEvent, error) {
	var env Envelope
	if err := json.Unmarshal(raw, &env); err != nil {
		return ParsedEvent{}, fmt.Errorf("JSON de evento inválido: %w", err)
	}

	if env.Version != SupportedEnvelopeVersion {
		return ParsedEvent{}, fmt.Errorf("versión de sobre no soportada: %d", env.Version)
	}

	evType := strings.TrimSpace(env.Type)
	if evType != EventCatalogCleaned && evType != EventRecommendationsReady {
		return ParsedEvent{}, fmt.Errorf("tipo de evento desconocido: %q", evType)
	}

	var occurredAt time.Time
	if rawTS := strings.TrimSpace(env.OccurredAt); rawTS != "" {
		parsed, err := time.Parse(time.RFC3339Nano, rawTS)
		if err != nil {
			return ParsedEvent{}, fmt.Errorf("occurredAt no es ISO-8601 válido (%q): %w", rawTS, err)
		}
		occurredAt = parsed.UTC()
	}

	var fields eventPayloadFields
	if len(env.Payload) > 0 && string(env.Payload) != "null" {
		if err := json.Unmarshal(env.Payload, &fields); err != nil {
			return ParsedEvent{}, fmt.Errorf("payload de evento inválido: %w", err)
		}
	}

	dataVersion := strings.TrimSpace(fields.DataVersion)
	if dataVersion == "" {
		dataVersion = strings.TrimSpace(fields.DataVersionAlt)
	}

	return ParsedEvent{
		Type:        evType,
		OccurredAt:  occurredAt,
		DataVersion: dataVersion,
		Version:     strings.TrimSpace(fields.Version),
		Status:      strings.TrimSpace(fields.Status),
	}, nil
}
