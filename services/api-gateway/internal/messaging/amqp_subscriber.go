package messaging

import (
	"context"
	"fmt"
	"log/slog"
	"sync"
	"sync/atomic"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"starflix/api-gateway/internal/config"
)

const (
	StatusConnected    = "connected"
	StatusReconnecting = "reconnecting"
)

// Handler recibe cada evento válido. Se invoca concurrentemente desde una goroutine
// por routing key, por lo que debe ser seguro para uso concurrente.
type Handler func(Event)

// Subscriber escucha routing keys del exchange topic mediante colas temporales exclusivas
// (una por routing key) y reconecta automáticamente ante caídas del broker.
type Subscriber struct {
	cfg         config.RabbitMQConfig
	routingKeys []string
	handler     Handler
	logger      *slog.Logger
	status      atomic.Value
}

// NewSubscriber construye un suscriptor listo para iniciarse con Start(ctx).
func NewSubscriber(cfg config.RabbitMQConfig, routingKeys []string, handler Handler, log *slog.Logger) *Subscriber {
	s := &Subscriber{
		cfg:         cfg,
		routingKeys: append([]string(nil), routingKeys...),
		handler:     handler,
		logger:      log,
	}
	s.status.Store(StatusReconnecting)
	return s
}

// Status devuelve el estado actual de conectividad con RabbitMQ ("connected" o "reconnecting").
func (s *Subscriber) Status() string {
	v, _ := s.status.Load().(string)
	if v == "" {
		return StatusReconnecting
	}
	return v
}

// Start mantiene la conexión y el consumo hasta que ctx sea cancelado.
func (s *Subscriber) Start(ctx context.Context) {
	delay := s.cfg.ReconnectDelay
	if delay <= 0 {
		delay = 3 * time.Second
	}

	for {
		if ctx.Err() != nil {
			return
		}

		err := s.consumeOnce(ctx)
		s.status.Store(StatusReconnecting)
		if ctx.Err() != nil {
			return
		}

		if s.logger != nil {
			s.logger.Warn(
				"conexión RabbitMQ interrumpida, reintentando",
				"exchange", s.cfg.Exchange,
				"retry_in_ms", delay.Milliseconds(),
				"error", errString(err),
			)
		}

		timer := time.NewTimer(delay)
		select {
		case <-ctx.Done():
			timer.Stop()
			return
		case <-timer.C:
		}
	}
}

func (s *Subscriber) consumeOnce(ctx context.Context) error {
	conn, err := amqp.Dial(s.cfg.URL)
	if err != nil {
		return fmt.Errorf("dial AMQP: %w", err)
	}
	defer conn.Close()

	ch, err := conn.Channel()
	if err != nil {
		return fmt.Errorf("abrir canal AMQP: %w", err)
	}
	defer ch.Close()

	if err := ch.Qos(10, 0, false); err != nil {
		return fmt.Errorf("configurar QoS: %w", err)
	}

	// Declaración idempotente del exchange durable topic (docs/arquitectura/contratos.md).
	if err := ch.ExchangeDeclare(s.cfg.Exchange, "topic", true, false, false, false, nil); err != nil {
		return fmt.Errorf("declarar exchange %q: %w", s.cfg.Exchange, err)
	}

	streams := make(map[string]<-chan amqp.Delivery, len(s.routingKeys))
	for _, key := range s.routingKeys {
		deliveries, err := subscribeTemporary(ch, s.cfg.Exchange, key)
		if err != nil {
			return err
		}
		streams[key] = deliveries
	}

	s.status.Store(StatusConnected)
	if s.logger != nil {
		s.logger.Info("api-gateway conectado a RabbitMQ y escuchando eventos",
			"exchange", s.cfg.Exchange,
			"routing_keys", s.routingKeys,
		)
	}

	connClose := conn.NotifyClose(make(chan *amqp.Error, 1))
	chClose := ch.NotifyClose(make(chan *amqp.Error, 1))

	// Una goroutine por routing key; terminan cuando el canal de deliveries se cierra
	// (cierre del canal AMQP, ya sea por el broker o por el defer de esta función).
	var wg sync.WaitGroup
	for key, deliveries := range streams {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for d := range deliveries {
				s.handleDelivery(key, d)
			}
		}()
	}
	defer wg.Wait()

	select {
	case <-ctx.Done():
		_ = ch.Close()
		return nil
	case amqpErr := <-connClose:
		return fmt.Errorf("conexión cerrada por broker: %v", amqpErr)
	case amqpErr := <-chClose:
		return fmt.Errorf("canal cerrado por broker: %v", amqpErr)
	}
}

// subscribeTemporary declara una cola temporal (nombre generado por el broker, no durable,
// auto-delete y exclusiva), la enlaza a la routing key y comienza a consumirla con ack manual.
// Cada suscriptor recibe así su propia copia del evento sin competir con las colas durables
// de otros servicios.
func subscribeTemporary(ch *amqp.Channel, exchange, routingKey string) (<-chan amqp.Delivery, error) {
	q, err := ch.QueueDeclare(
		"",    // nombre generado por RabbitMQ
		false, // durable
		true,  // auto-delete
		true,  // exclusive
		false, // no-wait
		nil,
	)
	if err != nil {
		return nil, fmt.Errorf("declarar cola temporal para %q: %w", routingKey, err)
	}

	if err := ch.QueueBind(q.Name, routingKey, exchange, false, nil); err != nil {
		return nil, fmt.Errorf("enlazar cola temporal a %q (%q): %w", exchange, routingKey, err)
	}

	deliveries, err := ch.Consume(q.Name, "api-gateway."+routingKey, false, true, false, false, nil)
	if err != nil {
		return nil, fmt.Errorf("consumir cola temporal de %q: %w", routingKey, err)
	}
	return deliveries, nil
}

func (s *Subscriber) handleDelivery(routingKey string, d amqp.Delivery) {
	ev, err := ParseEnvelope(d.Body)
	if err == nil && ev.Type != routingKey {
		err = fmt.Errorf("tipo %q no coincide con la routing key %q", ev.Type, routingKey)
	}
	if err != nil {
		if s.logger != nil {
			s.logger.Warn("descartando evento RabbitMQ inválido",
				"routing_key", routingKey,
				"message_id", d.MessageId,
				"error", err.Error(),
			)
		}
		_ = d.Nack(false, false)
		return
	}

	if s.handler != nil {
		s.handler(ev)
	}
	_ = d.Ack(false)

	if s.logger != nil {
		s.logger.Info("evento RabbitMQ recibido", "type", ev.Type, "message_id", d.MessageId, "data_version", ev.DataVersion)
	}
}

func errString(err error) string {
	if err == nil {
		return ""
	}
	return err.Error()
}
