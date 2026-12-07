package messaging

import (
	"context"
	"fmt"
	"log/slog"
	"sync/atomic"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"starflix/api-gateway/internal/config"
)

// AMQPSubscriber consume catalog.cleaned y recommendations.ready desde RabbitMQ con reconexión automática.
type AMQPSubscriber struct {
	cfg        config.RabbitMQConfig
	dispatcher *Dispatcher
	logger     *slog.Logger
	status     atomic.Value
}

// NewAMQPSubscriber construye un consumidor AMQP listo para iniciarse con Start(ctx).
func NewAMQPSubscriber(cfg config.RabbitMQConfig, sink EventSink, log *slog.Logger) *AMQPSubscriber {
	s := &AMQPSubscriber{
		cfg:        cfg,
		dispatcher: NewDispatcher(sink, log),
		logger:     log,
	}
	s.status.Store(StatusReconnecting)
	return s
}

// Status devuelve el estado actual de conectividad con RabbitMQ ("connected" o "reconnecting").
func (s *AMQPSubscriber) Status() string {
	v, _ := s.status.Load().(string)
	if v == "" {
		return StatusReconnecting
	}
	return v
}

// Start mantiene la conexión y el consumo hasta que ctx sea cancelado.
func (s *AMQPSubscriber) Start(ctx context.Context) {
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

func (s *AMQPSubscriber) consumeOnce(ctx context.Context) error {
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

	// Exchange durable topic según docs/arquitectura/contratos.md.
	if err := ch.ExchangeDeclare(
		s.cfg.Exchange,
		"topic",
		true,  // durable
		false, // auto-deleted
		false, // internal
		false, // no-wait
		nil,
	); err != nil {
		return fmt.Errorf("declarar exchange %q: %w", s.cfg.Exchange, err)
	}

	// Asegurar las colas durables del contrato y sus bindings al exchange.
	if err := declareAndBindDurableQueue(ch, s.cfg.Exchange, QueueCatalogCleaned, EventCatalogCleaned); err != nil {
		return err
	}
	if err := declareAndBindDurableQueue(ch, s.cfg.Exchange, QueueRecommendationsReady, EventRecommendationsReady); err != nil {
		return err
	}

	// Para catalog.cleaned (compartido con recommendation-service), usamos una cola exclusiva
	// no durable ligada al mismo routing key para recibir una copia sin competir por el mensaje.
	gatewayCleanedQueue, err := ch.QueueDeclare(
		"",    // nombre efímero generado por RabbitMQ
		false, // no durable (no agrega una 4ª cola durable)
		true,  // auto-delete al cerrar conexión
		true,  // exclusive
		false, // no-wait
		nil,
	)
	if err != nil {
		return fmt.Errorf("declarar cola efímera para %s: %w", EventCatalogCleaned, err)
	}
	if err := ch.QueueBind(gatewayCleanedQueue.Name, EventCatalogCleaned, s.cfg.Exchange, false, nil); err != nil {
		return fmt.Errorf("enlazar cola efímera a %s: %w", EventCatalogCleaned, err)
	}

	cleanedDeliveries, err := ch.Consume(
		gatewayCleanedQueue.Name,
		"api-gateway.catalog-cleaned",
		false, // ack manual
		true,  // exclusive
		false,
		false,
		nil,
	)
	if err != nil {
		return fmt.Errorf("consumir %s: %w", EventCatalogCleaned, err)
	}

	recReadyDeliveries, err := ch.Consume(
		QueueRecommendationsReady,
		"api-gateway.recommendations-ready",
		false, // ack manual
		false,
		false,
		false,
		nil,
	)
	if err != nil {
		return fmt.Errorf("consumir %s: %w", QueueRecommendationsReady, err)
	}

	s.status.Store(StatusConnected)
	if s.logger != nil {
		s.logger.Info("api-gateway conectado a RabbitMQ y escuchando eventos",
			"exchange", s.cfg.Exchange,
			"queues", []string{QueueCatalogCleaned, QueueRecommendationsReady},
		)
	}

	connClose := conn.NotifyClose(make(chan *amqp.Error, 1))
	chClose := ch.NotifyClose(make(chan *amqp.Error, 1))

	for {
		select {
		case <-ctx.Done():
			return nil
		case amqpErr := <-connClose:
			return fmt.Errorf("conexión cerrada por broker: %v", amqpErr)
		case amqpErr := <-chClose:
			return fmt.Errorf("canal cerrado por broker: %v", amqpErr)
		case d, ok := <-cleanedDeliveries:
			if !ok {
				return fmt.Errorf("canal de deliveries %s cerrado", EventCatalogCleaned)
			}
			s.handleDelivery(d)
		case d, ok := <-recReadyDeliveries:
			if !ok {
				return fmt.Errorf("canal de deliveries %s cerrado", EventRecommendationsReady)
			}
			s.handleDelivery(d)
		}
	}
}

func (s *AMQPSubscriber) handleDelivery(d amqp.Delivery) {
	_, err := s.dispatcher.HandleMessage(d.MessageId, d.Body)
	if err != nil {
		if s.logger != nil {
			s.logger.Warn("descartando evento RabbitMQ malformado",
				"routing_key", d.RoutingKey,
				"message_id", d.MessageId,
				"error", err.Error(),
			)
		}
		_ = d.Nack(false, false)
		return
	}
	_ = d.Ack(false)
}

func declareAndBindDurableQueue(ch *amqp.Channel, exchange, queueName, routingKey string) error {
	if _, err := ch.QueueDeclare(
		queueName,
		true,  // durable
		false, // auto-delete
		false, // exclusive
		false, // no-wait
		nil,
	); err != nil {
		return fmt.Errorf("declarar cola durable %q: %w", queueName, err)
	}
	if err := ch.QueueBind(queueName, routingKey, exchange, false, nil); err != nil {
		return fmt.Errorf("enlazar cola %q a %q (%q): %w", queueName, exchange, routingKey, err)
	}
	return nil
}

func errString(err error) string {
	if err == nil {
		return ""
	}
	return err.Error()
}
