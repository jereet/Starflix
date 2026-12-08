package sse

import (
	"encoding/json"

	"starflix/api-gateway/internal/messaging"
)

const (
	// EventInteractionsAvailable se emite al recibir catalog.cleaned.
	EventInteractionsAvailable = "interactions.available"
	// EventRecommendationsAvailable se emite al recibir recommendations.ready.
	EventRecommendationsAvailable = "recommendations.available"
)

type availabilityData struct {
	DataVersion *string `json:"dataVersion"`
}

// FromMessage traduce un evento de RabbitMQ al evento SSE correspondiente.
// Devuelve false si el tipo no tiene equivalente SSE.
func FromMessage(ev messaging.Event) (Event, bool) {
	var name string
	switch ev.Type {
	case messaging.EventCatalogCleaned:
		name = EventInteractionsAvailable
	case messaging.EventRecommendationsReady:
		name = EventRecommendationsAvailable
	default:
		return Event{}, false
	}

	var data availabilityData
	if ev.DataVersion != "" {
		v := ev.DataVersion
		data.DataVersion = &v
	}
	raw, _ := json.Marshal(data)
	return Event{Name: name, Data: raw}, true
}
