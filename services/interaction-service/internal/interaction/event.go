package interaction

import "time"

const (
	// EventTypeReceived is the routing key and envelope type for new interactions.
	EventTypeReceived = "interaction.received"
	// EventVersion is the current event envelope version.
	EventVersion = 1
)

// EventPayload is the interaction.received payload.
type EventPayload struct {
	InteractionID string  `json:"interaction_id"`
	UserID        string  `json:"user_id"`
	MovieID       string  `json:"movie_id"`
	Rating        int     `json:"rating"`
	Comment       *string `json:"comment"`
	CreatedAt     string  `json:"created_at"`
}

// Event is the versioned RabbitMQ envelope.
type Event struct {
	Version    int          `json:"version"`
	Type       string       `json:"type"`
	OccurredAt string       `json:"occurredAt"`
	Payload    EventPayload `json:"payload"`
}

// NewEvent builds an interaction.received event using second-precision UTC.
func NewEvent(input Input, interactionID string, now time.Time) Event {
	timestamp := now.UTC().Truncate(time.Second).Format(time.RFC3339)

	return Event{
		Version:    EventVersion,
		Type:       EventTypeReceived,
		OccurredAt: timestamp,
		Payload: EventPayload{
			InteractionID: interactionID,
			UserID:        input.UserID,
			MovieID:       input.MovieID,
			Rating:        input.Rating,
			Comment:       input.Comment,
			CreatedAt:     timestamp,
		},
	}
}
