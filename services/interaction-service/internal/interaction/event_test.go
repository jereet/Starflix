package interaction

import (
	"encoding/json"
	"testing"
	"time"
)

func TestNewEventBuildsEnvelope(t *testing.T) {
	now := time.Date(2026, 12, 3, 12, 34, 56, 789000000, time.UTC)
	input := Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
		Comment: stringPointer("Muy buena película"),
	}

	event := NewEvent(input, "int_01930b1e-0000-7000-8000-000000000000", now)

	if event.Version != 1 {
		t.Errorf("Version = %d, want 1", event.Version)
	}
	if event.Type != EventTypeReceived {
		t.Errorf("Type = %q, want %q", event.Type, EventTypeReceived)
	}
	if event.OccurredAt != "2026-12-03T12:34:56Z" {
		t.Errorf("OccurredAt = %q, want second-precision UTC", event.OccurredAt)
	}
	if event.Payload.CreatedAt != event.OccurredAt {
		t.Errorf("CreatedAt = %q, want %q", event.Payload.CreatedAt, event.OccurredAt)
	}
	if event.Payload.Comment == nil || *event.Payload.Comment != "Muy buena película" {
		t.Errorf("Comment = %v, want payload comment", event.Payload.Comment)
	}
}

func TestNewEventSerializesCommentAsNull(t *testing.T) {
	input := Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
	}

	event := NewEvent(input, "int_test", time.Now())
	body, err := json.Marshal(event)
	if err != nil {
		t.Fatalf("Marshal() error = %v", err)
	}

	var decoded map[string]any
	if err := json.Unmarshal(body, &decoded); err != nil {
		t.Fatalf("Unmarshal() error = %v", err)
	}

	payload := decoded["payload"].(map[string]any)
	comment, exists := payload["comment"]
	if !exists {
		t.Fatal("payload.comment is missing")
	}
	if comment != nil {
		t.Errorf("payload.comment = %v, want null", comment)
	}
	if payload["interaction_id"] != "int_test" {
		t.Errorf("payload.interaction_id = %v", payload["interaction_id"])
	}
}
