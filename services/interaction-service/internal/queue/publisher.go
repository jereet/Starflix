package queue

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"sync"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

const (
	// ExchangeName is the shared Starflix topic exchange.
	ExchangeName = "starflix.events"
	// RoutingKeyReceived is the routing key for new interactions.
	RoutingKeyReceived = "interaction.received"
)

var (
	// ErrUnavailable means there is no usable AMQP channel.
	ErrUnavailable = errors.New("rabbitmq unavailable")
	// ErrReturned means the broker returned the mandatory message.
	ErrReturned = errors.New("message returned by broker")
	// ErrNacked means the broker negatively acknowledged the publish.
	ErrNacked = errors.New("message not confirmed by broker")
	// ErrConfirmTimeout means no publisher confirm arrived in time.
	ErrConfirmTimeout = errors.New("publish confirm timeout")
)

type amqpPublisher struct {
	ch       *amqp.Channel
	confirms chan amqp.Confirmation
	returns  chan amqp.Return
	timeout  time.Duration
	mu       sync.Mutex
}

func (p *amqpPublisher) Publish(ctx context.Context, event interaction.Event) error {
	body, err := json.Marshal(event)
	if err != nil {
		return fmt.Errorf("marshal event: %w", err)
	}

	messageID := event.Payload.InteractionID
	if messageID == "" {
		return fmt.Errorf("missing interaction id")
	}

	p.mu.Lock()
	defer p.mu.Unlock()

	if p.ch.IsClosed() {
		return ErrUnavailable
	}

	// Any leftovers belong to a previous publish. Correlating by sequence
	// number below protects against a delayed confirm from that publish.
	drain(p.confirms)
	drain(p.returns)

	sequence := p.ch.GetNextPublishSeqNo()

	err = p.ch.PublishWithContext(ctx, ExchangeName, RoutingKeyReceived, true, false, amqp.Publishing{
		ContentType:  "application/json",
		DeliveryMode: amqp.Persistent,
		MessageId:    messageID,
		Type:         event.Type,
		AppId:        "interaction-service",
		Timestamp:    time.Now().UTC(),
		Body:         body,
	})
	if err != nil {
		return fmt.Errorf("publish: %w", err)
	}

	timer := time.NewTimer(p.timeout)
	defer timer.Stop()

	for {
		select {
		case returned := <-p.returns:
			if returned.MessageId == messageID {
				return fmt.Errorf("%w: %s", ErrReturned, returned.ReplyText)
			}
		case confirmation := <-p.confirms:
			if confirmation.DeliveryTag != sequence {
				continue
			}
			if confirmation.Ack {
				return nil
			}
			return ErrNacked
		case <-timer.C:
			return ErrConfirmTimeout
		case <-ctx.Done():
			return ctx.Err()
		}
	}
}

func (p *amqpPublisher) Close() error {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.ch.IsClosed() {
		return nil
	}
	return p.ch.Close()
}

func drain[T any](ch chan T) {
	for {
		select {
		case <-ch:
		default:
			return
		}
	}
}
