package queue

import (
	"context"
	"fmt"
	"log/slog"
	"net"
	"sync"
	"sync/atomic"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

const (
	initialBackoff = time.Second
	maxBackoff     = 30 * time.Second
	dialTimeout    = 5 * time.Second
)

// Manager owns the AMQP connection and reconnects in the background.
type Manager struct {
	url            string
	confirmTimeout time.Duration
	log            *slog.Logger

	mu        sync.RWMutex
	publisher *amqpPublisher
	healthy   atomic.Bool

	done chan struct{}
}

// NewManager builds a publisher manager. Call Run in a goroutine.
func NewManager(url string, confirmTimeout time.Duration, log *slog.Logger) *Manager {
	if log == nil {
		log = slog.Default()
	}
	return &Manager{
		url:            url,
		confirmTimeout: confirmTimeout,
		log:            log,
		done:           make(chan struct{}),
	}
}

// Run keeps the AMQP connection alive until ctx is canceled.
func (m *Manager) Run(ctx context.Context) {
	defer close(m.done)

	backoff := initialBackoff
	for {
		if ctx.Err() != nil {
			return
		}

		conn, publisher, closed, err := m.connect()
		if err != nil {
			m.log.Warn("rabbitmq connection failed", "error", err, "retry_in", backoff.String())
			if !sleep(ctx, backoff) {
				return
			}
			backoff = nextBackoff(backoff)
			continue
		}

		m.setPublisher(publisher)
		m.healthy.Store(true)
		m.log.Info("rabbitmq connected", "exchange", ExchangeName)
		backoff = initialBackoff

		select {
		case <-ctx.Done():
		case amqpErr := <-closed:
			if amqpErr != nil {
				m.log.Warn("rabbitmq channel closed", "error", amqpErr.Error())
			} else {
				m.log.Warn("rabbitmq channel closed")
			}
		}

		m.healthy.Store(false)
		m.clearPublisher(publisher)
		_ = publisher.Close()
		_ = conn.Close()

		if ctx.Err() != nil {
			return
		}
		if !sleep(ctx, initialBackoff) {
			return
		}
	}
}

// Wait blocks until Run has finished.
func (m *Manager) Wait() {
	<-m.done
}

// Healthy reports whether the AMQP channel is ready for publishing.
func (m *Manager) Healthy() bool {
	return m.healthy.Load()
}

// Publish sends one interaction event through the current channel.
func (m *Manager) Publish(ctx context.Context, event interaction.Event) error {
	m.mu.RLock()
	publisher := m.publisher
	m.mu.RUnlock()

	if publisher == nil {
		return ErrUnavailable
	}
	return publisher.Publish(ctx, event)
}

func (m *Manager) connect() (*amqp.Connection, *amqpPublisher, chan *amqp.Error, error) {
	conn, err := amqp.DialConfig(m.url, amqp.Config{
		Heartbeat: 10 * time.Second,
		Dial: func(network, addr string) (net.Conn, error) {
			return net.DialTimeout(network, addr, dialTimeout)
		},
		Properties: amqp.Table{
			"connection_name": "interaction-service",
		},
	})
	if err != nil {
		return nil, nil, nil, fmt.Errorf("dial: %w", err)
	}

	ch, err := conn.Channel()
	if err != nil {
		_ = conn.Close()
		return nil, nil, nil, fmt.Errorf("open channel: %w", err)
	}

	if err := ch.ExchangeDeclare(ExchangeName, "topic", true, false, false, false, nil); err != nil {
		_ = ch.Close()
		_ = conn.Close()
		return nil, nil, nil, fmt.Errorf("declare exchange: %w", err)
	}

	if err := ch.Confirm(false); err != nil {
		_ = ch.Close()
		_ = conn.Close()
		return nil, nil, nil, fmt.Errorf("enable publisher confirms: %w", err)
	}

	publisher := &amqpPublisher{
		ch:       ch,
		confirms: ch.NotifyPublish(make(chan amqp.Confirmation, 16)),
		returns:  ch.NotifyReturn(make(chan amqp.Return, 16)),
		timeout:  m.confirmTimeout,
	}
	closed := ch.NotifyClose(make(chan *amqp.Error, 1))

	return conn, publisher, closed, nil
}

func (m *Manager) setPublisher(publisher *amqpPublisher) {
	m.mu.Lock()
	m.publisher = publisher
	m.mu.Unlock()
}

func (m *Manager) clearPublisher(publisher *amqpPublisher) {
	m.mu.Lock()
	if m.publisher == publisher {
		m.publisher = nil
	}
	m.mu.Unlock()
}

func nextBackoff(current time.Duration) time.Duration {
	next := current * 2
	if next > maxBackoff {
		return maxBackoff
	}
	return next
}

func sleep(ctx context.Context, duration time.Duration) bool {
	timer := time.NewTimer(duration)
	defer timer.Stop()

	select {
	case <-ctx.Done():
		return false
	case <-timer.C:
		return true
	}
}
