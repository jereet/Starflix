package consumer

import (
	"context"
	"fmt"
	"log/slog"
	"net"
	"sync"
	"sync/atomic"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"github.com/jereet/Starflix/services/interaction-worker/internal/repository"
)

const (
	// ExchangeName is the shared Starflix topic exchange.
	ExchangeName = "starflix.events"
	// QueueName is the durable interaction ingestion queue.
	QueueName = "interactions"
	// RoutingKeyCreated is the routing key for new interactions.
	RoutingKeyCreated = "interaction.created"

	initialBackoff = time.Second
	maxBackoff     = 30 * time.Second
	dialTimeout    = 5 * time.Second
)

// Persister persists one interaction through Repository.
type Persister interface {
	UpsertReview(ctx context.Context, input repository.UpsertReviewInput) (repository.Review, error)
}

// Manager owns the AMQP connection, topology and consumer pool.
type Manager struct {
	url          string
	repo         Persister
	concurrency  int
	prefetch     int
	retryInitial time.Duration
	retryMax     time.Duration
	log          *slog.Logger

	healthy atomic.Bool

	attemptsMu sync.Mutex
	attempts   map[string]int

	done chan struct{}
}

// NewManager builds the consumer manager. Call Run in a goroutine.
func NewManager(
	url string,
	repo Persister,
	concurrency int,
	prefetch int,
	retryInitial time.Duration,
	retryMax time.Duration,
	log *slog.Logger,
) *Manager {
	if log == nil {
		log = slog.Default()
	}
	return &Manager{
		url:          url,
		repo:         repo,
		concurrency:  concurrency,
		prefetch:     prefetch,
		retryInitial: retryInitial,
		retryMax:     retryMax,
		log:          log,
		attempts:     make(map[string]int),
		done:         make(chan struct{}),
	}
}

// Run keeps the AMQP consumer alive until ctx is canceled.
func (m *Manager) Run(ctx context.Context) {
	defer close(m.done)

	backoff := initialBackoff
	for {
		if ctx.Err() != nil {
			return
		}

		conn, channel, deliveries, closed, err := m.connect()
		if err != nil {
			m.log.Warn("rabbitmq connection failed", "error", err, "retry_in", backoff.String())
			if !sleep(ctx, backoff) {
				return
			}
			backoff = nextBackoff(backoff, maxBackoff)
			continue
		}

		m.healthy.Store(true)
		m.log.Info("rabbitmq connected",
			"queue", QueueName,
			"concurrency", m.concurrency,
			"prefetch", m.prefetch,
		)
		backoff = initialBackoff

		m.consume(ctx, channel, deliveries, closed)

		m.healthy.Store(false)
		_ = channel.Close()
		_ = conn.Close()

		if ctx.Err() != nil {
			return
		}
		m.log.Warn("rabbitmq connection lost", "retry_in", initialBackoff.String())
		if !sleep(ctx, initialBackoff) {
			return
		}
	}
}

// Wait blocks until Run has finished.
func (m *Manager) Wait() {
	<-m.done
}

// Healthy reports whether the AMQP consumer is active.
func (m *Manager) Healthy() bool {
	return m.healthy.Load()
}

func (m *Manager) connect() (*amqp.Connection, *amqp.Channel, <-chan amqp.Delivery, chan *amqp.Error, error) {
	conn, err := amqp.DialConfig(m.url, amqp.Config{
		Heartbeat: 10 * time.Second,
		Dial: func(network, addr string) (net.Conn, error) {
			return net.DialTimeout(network, addr, dialTimeout)
		},
		Properties: amqp.Table{
			"connection_name": "interaction-worker",
		},
	})
	if err != nil {
		return nil, nil, nil, nil, fmt.Errorf("dial: %w", err)
	}

	channel, err := conn.Channel()
	if err != nil {
		_ = conn.Close()
		return nil, nil, nil, nil, fmt.Errorf("open channel: %w", err)
	}

	if err := m.declareTopology(channel); err != nil {
		_ = channel.Close()
		_ = conn.Close()
		return nil, nil, nil, nil, err
	}

	if err := channel.Qos(m.prefetch, 0, false); err != nil {
		_ = channel.Close()
		_ = conn.Close()
		return nil, nil, nil, nil, fmt.Errorf("set qos: %w", err)
	}

	deliveries, err := channel.Consume(QueueName, "interaction-worker", false, false, false, false, nil)
	if err != nil {
		_ = channel.Close()
		_ = conn.Close()
		return nil, nil, nil, nil, fmt.Errorf("consume: %w", err)
	}

	closed := channel.NotifyClose(make(chan *amqp.Error, 1))
	return conn, channel, deliveries, closed, nil
}

func (m *Manager) declareTopology(channel *amqp.Channel) error {
	//Exchange is declared in interaction-service, but the declaration is idempotent, so we can declare it here as well to ensure it exists.
	if err := channel.ExchangeDeclare(ExchangeName, "topic", true, false, false, false, nil); err != nil {
		return fmt.Errorf("declare exchange: %w", err)
	}
	if _, err := channel.QueueDeclare(QueueName, true, false, false, false, nil); err != nil {
		return fmt.Errorf("declare queue: %w", err)
	}
	if err := channel.QueueBind(QueueName, RoutingKeyCreated, ExchangeName, false, nil); err != nil {
		return fmt.Errorf("bind queue: %w", err)
	}
	return nil
}

func (m *Manager) consume(
	ctx context.Context,
	channel *amqp.Channel,
	deliveries <-chan amqp.Delivery,
	closed <-chan *amqp.Error,
) {
	workerCtx, cancel := context.WithCancel(ctx)
	defer cancel()

	var wg sync.WaitGroup
	wg.Add(m.concurrency)
	for i := 0; i < m.concurrency; i++ {
		go func() {
			defer wg.Done()
			m.work(workerCtx, deliveries)
		}()
	}

	select {
	case <-ctx.Done():
	case amqpErr := <-closed:
		if amqpErr != nil {
			m.log.Warn("rabbitmq channel closed", "error", amqpErr.Error())
		} else {
			m.log.Warn("rabbitmq channel closed")
		}
	}

	cancel()
	// Closing the channel stops deliveries and requeues in-flight messages.
	_ = channel.Close()
	wg.Wait()
}

func (m *Manager) work(ctx context.Context, deliveries <-chan amqp.Delivery) {
	for {
		select {
		case <-ctx.Done():
			return
		case delivery, ok := <-deliveries:
			if !ok {
				return
			}
			if ctx.Err() != nil {
				return
			}
			m.handle(ctx, delivery)
		}
	}
}

func nextBackoff(current, maximum time.Duration) time.Duration {
	next := current * 2
	if next > maximum {
		return maximum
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
