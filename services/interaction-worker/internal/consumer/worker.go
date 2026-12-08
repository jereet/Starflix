package consumer

import (
	"context"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"github.com/jereet/Starflix/services/interaction-worker/internal/event"
	"github.com/jereet/Starflix/services/interaction-worker/internal/repository"
)

func (m *Manager) handle(ctx context.Context, delivery amqp.Delivery) {
	if ctx.Err() != nil {
		return
	}

	envelope, err := event.Decode(delivery.Body)
	if err != nil {
		m.log.Error("discarding invalid interaction message",
			"error", err.Error(),
			"message_id", delivery.MessageId,
			"redelivered", delivery.Redelivered,
		)
		m.ack(delivery)
		return
	}

	payload := envelope.Payload
	logger := m.log.With(
		"interaction_id", payload.InteractionID,
		"message_id", delivery.MessageId,
		"user_id", payload.UserID,
		"movie_id", payload.MovieID,
	)

	_, err = m.repo.UpsertReview(ctx, repository.UpsertReviewInput{
		MovieID: payload.MovieID,
		UserID:  payload.UserID,
		Rating:  payload.Rating,
		Comment: payload.CommentValue(),
	})
	if err == nil {
		m.resetAttempts(payload.InteractionID)
		logger.Info("interaction persisted")
		m.ack(delivery)
		return
	}

	if ctx.Err() != nil {
		// The message stays unacked and the broker requeues it on channel close.
		return
	}

	if repository.IsPermanent(err) {
		m.resetAttempts(payload.InteractionID)
		logger.Error("discarding interaction rejected by repository", "error", err.Error())
		m.ack(delivery)
		return
	}

	attempt := m.nextAttempt(payload.InteractionID)
	delay := m.delayFor(attempt)
	logger.Warn("repository unavailable; retrying interaction",
		"error", err.Error(),
		"attempt", attempt,
		"retry_in", delay.String(),
		"redelivered", delivery.Redelivered,
	)

	if !sleep(ctx, delay) {
		return
	}

	if nackErr := delivery.Nack(false, true); nackErr != nil {
		logger.Warn("failed to requeue interaction", "error", nackErr.Error())
	}
}

func (m *Manager) ack(delivery amqp.Delivery) {
	if err := delivery.Ack(false); err != nil {
		m.log.Warn("failed to ack interaction",
			"error", err.Error(),
			"message_id", delivery.MessageId,
		)
	}
}

func (m *Manager) nextAttempt(interactionID string) int {
	m.attemptsMu.Lock()
	defer m.attemptsMu.Unlock()

	m.attempts[interactionID]++
	return m.attempts[interactionID]
}

func (m *Manager) delayFor(attempt int) time.Duration {
	delay := m.retryInitial
	for i := 1; i < attempt && delay < m.retryMax; i++ {
		delay *= 2
	}
	if delay > m.retryMax {
		return m.retryMax
	}
	return delay
}

func (m *Manager) resetAttempts(interactionID string) {
	m.attemptsMu.Lock()
	delete(m.attempts, interactionID)
	m.attemptsMu.Unlock()
}
