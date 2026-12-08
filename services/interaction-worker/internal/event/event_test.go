package event

import (
	"encoding/json"
	"strings"
	"testing"
)

func validEnvelope() Envelope {
	comment := "Muy buena película"
	return Envelope{
		Version:    Version,
		Type:       TypeCreated,
		OccurredAt: "2026-12-03T12:34:56Z",
		Payload: Payload{
			InteractionID: "int_01930b1e-0000-7000-8000-000000000000",
			UserID:        "usr_0001",
			MovieID:       "507f1f77bcf86cd799439011",
			Rating:        4,
			Comment:       &comment,
			CreatedAt:     "2026-12-03T12:34:56Z",
		},
	}
}

func encode(t *testing.T, envelope Envelope) []byte {
	t.Helper()
	body, err := json.Marshal(envelope)
	if err != nil {
		t.Fatalf("marshal envelope: %v", err)
	}
	return body
}

func TestDecodeValidMessage(t *testing.T) {
	envelope, err := Decode(encode(t, validEnvelope()))
	if err != nil {
		t.Fatalf("Decode() error = %v", err)
	}

	if envelope.Payload.InteractionID != "int_01930b1e-0000-7000-8000-000000000000" {
		t.Errorf("InteractionID = %q", envelope.Payload.InteractionID)
	}
	if got := envelope.Payload.CommentValue(); got != "Muy buena película" {
		t.Errorf("CommentValue() = %q", got)
	}
}

func TestCommentValueHandlesNilAndWhitespace(t *testing.T) {
	payload := Payload{}
	if got := payload.CommentValue(); got != "" {
		t.Errorf("CommentValue() = %q, want empty", got)
	}

	comment := "  texto  "
	payload.Comment = &comment
	if got := payload.CommentValue(); got != "texto" {
		t.Errorf("CommentValue() = %q, want trimmed", got)
	}
}

func TestDecodeRejectsInvalidMessages(t *testing.T) {
	tests := []struct {
		name   string
		mutate func(*Envelope)
	}{
		{name: "wrong version", mutate: func(e *Envelope) { e.Version = 2 }},
		{name: "wrong type", mutate: func(e *Envelope) { e.Type = "other.event" }},
		{name: "missing occurredAt", mutate: func(e *Envelope) { e.OccurredAt = "" }},
		{name: "invalid occurredAt", mutate: func(e *Envelope) { e.OccurredAt = "yesterday" }},
		{name: "missing interaction id", mutate: func(e *Envelope) { e.Payload.InteractionID = " " }},
		{name: "malformed user", mutate: func(e *Envelope) { e.Payload.UserID = "usr_1" }},
		{name: "user zero", mutate: func(e *Envelope) { e.Payload.UserID = "usr_0000" }},
		{name: "user out of range", mutate: func(e *Envelope) { e.Payload.UserID = "usr_2001" }},
		{name: "malformed movie", mutate: func(e *Envelope) { e.Payload.MovieID = "not-an-object-id" }},
		{name: "rating too low", mutate: func(e *Envelope) { e.Payload.Rating = 0 }},
		{name: "rating too high", mutate: func(e *Envelope) { e.Payload.Rating = 6 }},
		{name: "missing created_at", mutate: func(e *Envelope) { e.Payload.CreatedAt = "" }},
		{name: "invalid created_at", mutate: func(e *Envelope) { e.Payload.CreatedAt = "03/12/2026" }},
		{name: "comment too long", mutate: func(e *Envelope) {
			comment := strings.Repeat("x", MaxCommentLength+1)
			e.Payload.Comment = &comment
		}},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			envelope := validEnvelope()
			test.mutate(&envelope)

			if _, err := Decode(encode(t, envelope)); err == nil {
				t.Fatal("Decode() error = nil, want error")
			}
		})
	}
}

func TestDecodeRejectsMalformedBody(t *testing.T) {
	if _, err := Decode([]byte("{not json")); err == nil {
		t.Fatal("Decode() error = nil, want error")
	}
	if _, err := Decode(nil); err == nil {
		t.Fatal("Decode(nil) error = nil, want error")
	}
}
