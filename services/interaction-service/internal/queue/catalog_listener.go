package queue

import (
	"context"
	"fmt"
	"log/slog"
	"net"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"
)

// RoutingKeyCatalogCleaned is the routing key of the end-of-curation event.
const RoutingKeyCatalogCleaned = "catalog.cleaned"

// ReadinessTracker is the readiness state fed by the catalog listener.
type ReadinessTracker interface {
	Ready() bool
	Done() <-chan struct{}
	HandleCatalogCleaned(body []byte) bool
	SyncFromState(ctx context.Context)
}

// CatalogListener subscribes to catalog.cleaned through a temporary exclusive
// queue (broker-generated name, non-durable, auto-delete) bound to
// starflix.events. It never consumes the durable catalog.cleaned queue, which
// belongs to recommendation-service.
//
// On every (re)connection it first declares, binds and starts consuming the
// temporary queue and only then reads systemState from Repository, so an event
// published between both steps cannot be lost. It stops once the service is
// ready, because readiness never goes back.
type CatalogListener struct {
	url     string
	tracker ReadinessTracker
	log     *slog.Logger
	done    chan struct{}
}

// NewCatalogListener builds a listener. Call Run in a goroutine.
func NewCatalogListener(url string, tracker ReadinessTracker, log *slog.Logger) *CatalogListener {
	if log == nil {
		log = slog.Default()
	}
	return &CatalogListener{
		url:     url,
		tracker: tracker,
		log:     log,
		done:    make(chan struct{}),
	}
}

// Wait blocks until Run has finished.
func (l *CatalogListener) Wait() {
	<-l.done
}

// Run keeps the subscription alive until ctx is canceled or the service is ready.
func (l *CatalogListener) Run(ctx context.Context) {
	defer close(l.done)

	backoff := initialBackoff
	for {
		if ctx.Err() != nil || l.tracker.Ready() {
			return
		}

		conn, ch, deliveries, closed, err := l.subscribe()
		if err != nil {
			l.log.Warn("catalog.cleaned subscription failed", "error", err, "retry_in", backoff.String())
			if !sleep(ctx, backoff) {
				return
			}
			backoff = nextBackoff(backoff)
			continue
		}
		backoff = initialBackoff
		l.log.Info("subscribed to catalog.cleaned", "exchange", ExchangeName)

		// The subscription is active: now the warm-start fallback can read
		// systemState without missing an event published meanwhile.
		syncCtx, cancelSync := context.WithCancel(ctx)
		go l.tracker.SyncFromState(syncCtx)

		l.consume(ctx, deliveries, closed)

		cancelSync()
		_ = ch.Close()
		_ = conn.Close()

		if ctx.Err() != nil || l.tracker.Ready() {
			return
		}
		if !sleep(ctx, initialBackoff) {
			return
		}
	}
}

func (l *CatalogListener) consume(ctx context.Context, deliveries <-chan amqp.Delivery, closed chan *amqp.Error) {
	for {
		select {
		case <-ctx.Done():
			return
		case <-l.tracker.Done():
			l.log.Info("interactions ready, closing catalog.cleaned subscription")
			return
		case amqpErr := <-closed:
			if amqpErr != nil {
				l.log.Warn("catalog.cleaned channel closed", "error", amqpErr.Error())
			} else {
				l.log.Warn("catalog.cleaned channel closed")
			}
			return
		case delivery, ok := <-deliveries:
			if !ok {
				l.log.Warn("catalog.cleaned deliveries closed")
				return
			}
			l.tracker.HandleCatalogCleaned(delivery.Body)
		}
	}
}

func (l *CatalogListener) subscribe() (*amqp.Connection, *amqp.Channel, <-chan amqp.Delivery, chan *amqp.Error, error) {
	conn, err := amqp.DialConfig(l.url, amqp.Config{
		Heartbeat: 10 * time.Second,
		Dial: func(network, addr string) (net.Conn, error) {
			return net.DialTimeout(network, addr, dialTimeout)
		},
		Properties: amqp.Table{
			"connection_name": "interaction-service-readiness",
		},
	})
	if err != nil {
		return nil, nil, nil, nil, fmt.Errorf("dial: %w", err)
	}

	fail := func(step string, err error) (*amqp.Connection, *amqp.Channel, <-chan amqp.Delivery, chan *amqp.Error, error) {
		_ = conn.Close()
		return nil, nil, nil, nil, fmt.Errorf("%s: %w", step, err)
	}

	ch, err := conn.Channel()
	if err != nil {
		return fail("open channel", err)
	}
	if err := ch.ExchangeDeclare(ExchangeName, "topic", true, false, false, false, nil); err != nil {
		return fail("declare exchange", err)
	}

	// Name "" lets the broker generate it; durable=false, autoDelete=true, exclusive=true.
	queue, err := ch.QueueDeclare("", false, true, true, false, nil)
	if err != nil {
		return fail("declare temporary queue", err)
	}
	if err := ch.QueueBind(queue.Name, RoutingKeyCatalogCleaned, ExchangeName, false, nil); err != nil {
		return fail("bind temporary queue", err)
	}

	// autoAck: the queue is private and the event is idempotent for readiness.
	deliveries, err := ch.Consume(queue.Name, "interaction-service-readiness", true, true, false, false, nil)
	if err != nil {
		return fail("consume temporary queue", err)
	}

	closed := ch.NotifyClose(make(chan *amqp.Error, 1))
	return conn, ch, deliveries, closed, nil
}
