package event

import (
	"encoding/json"
	"errors"
	"fmt"
	"regexp"
	"strconv"
	"strings"
	"time"
)

const (
	// TypeCreated is the routing key and envelope type consumed by the worker.
	TypeCreated = "interaction.created"
	// Version is the only supported envelope version.
	Version = 1
	// MaxMessageBytes bounds the accepted AMQP body size.
	MaxMessageBytes = 1 << 20
	// MaxCommentLength mirrors the interaction-service contract.
	MaxCommentLength = 2000
)

var (
	errInvalid = errors.New("invalid interaction message")

	movieIDPattern = regexp.MustCompile(`^[a-fA-F0-9]{24}$`)
	userIDPattern  = regexp.MustCompile(`^usr_[0-9]{4}$`)
)

// Payload is the interaction.created payload.
type Payload struct {
	InteractionID string  `json:"interaction_id"`
	UserID        string  `json:"user_id"`
	MovieID       string  `json:"movie_id"`
	Rating        int     `json:"rating"`
	Comment       *string `json:"comment"`
	CreatedAt     string  `json:"created_at"`
}

// Envelope is the versioned RabbitMQ message.
type Envelope struct {
	Version    int     `json:"version"`
	Type       string  `json:"type"`
	OccurredAt string  `json:"occurredAt"`
	Payload    Payload `json:"payload"`
}

// Decode parses and validates a message body.
func Decode(body []byte) (Envelope, error) {
	if len(body) == 0 {
		return Envelope{}, fmt.Errorf("%w: empty body", errInvalid)
	}
	if len(body) > MaxMessageBytes {
		return Envelope{}, fmt.Errorf("%w: body exceeds %d bytes", errInvalid, MaxMessageBytes)
	}

	var envelope Envelope
	if err := json.Unmarshal(body, &envelope); err != nil {
		return Envelope{}, fmt.Errorf("%w: decode JSON: %v", errInvalid, err)
	}
	if err := envelope.validate(); err != nil {
		return Envelope{}, err
	}
	return envelope, nil
}

func (e Envelope) validate() error {
	if e.Version != Version {
		return fmt.Errorf("%w: unsupported version %d", errInvalid, e.Version)
	}
	if e.Type != TypeCreated {
		return fmt.Errorf("%w: unexpected type %q", errInvalid, e.Type)
	}
	if !isRFC3339(e.OccurredAt) {
		return fmt.Errorf("%w: occurredAt must be an ISO-8601 timestamp", errInvalid)
	}
	return e.Payload.validate()
}

func (p Payload) validate() error {
	if strings.TrimSpace(p.InteractionID) == "" {
		return fmt.Errorf("%w: interaction_id is required", errInvalid)
	}
	if !userIDPattern.MatchString(p.UserID) {
		return fmt.Errorf("%w: user_id %q is malformed", errInvalid, p.UserID)
	}
	numeric, err := strconv.Atoi(p.UserID[len("usr_"):])
	if err != nil || numeric < 1 || numeric > 2000 {
		return fmt.Errorf("%w: user_id %q is outside usr_0001..usr_2000", errInvalid, p.UserID)
	}
	if !movieIDPattern.MatchString(p.MovieID) {
		return fmt.Errorf("%w: movie_id %q is not a valid ObjectId", errInvalid, p.MovieID)
	}
	if p.Rating < 1 || p.Rating > 5 {
		return fmt.Errorf("%w: rating %d is outside 1..5", errInvalid, p.Rating)
	}
	if p.Comment != nil && len(strings.TrimSpace(*p.Comment)) > MaxCommentLength {
		return fmt.Errorf("%w: comment exceeds %d characters", errInvalid, MaxCommentLength)
	}
	if !isRFC3339(p.CreatedAt) {
		return fmt.Errorf("%w: created_at must be an ISO-8601 timestamp", errInvalid)
	}
	return nil
}

// CommentValue returns the trimmed comment, or an empty string when absent.
func (p Payload) CommentValue() string {
	if p.Comment == nil {
		return ""
	}
	return strings.TrimSpace(*p.Comment)
}

func isRFC3339(raw string) bool {
	if strings.TrimSpace(raw) == "" {
		return false
	}
	_, err := time.Parse(time.RFC3339, raw)
	return err == nil
}
