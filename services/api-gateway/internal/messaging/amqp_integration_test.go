//go:build integration

package messaging

import (
	"bytes"
	"context"
	"os"
	"sync"
	"testing"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
)

func TestSubscriberRealRabbitMQIntegration(t *testing.T) {
	amqpURL := os.Getenv("TEST_RABBITMQ_URL")
	if amqpURL == "" {
		amqpURL = "amqp://starflix:starflix@127.0.0.1:5672/"
	}
	exchange := os.Getenv("TEST_RABBITMQ_EXCHANGE")
	if exchange == "" {
		exchange = "starflix.events"
	}

	var mu sync.Mutex
	var received []Event
	sub := NewSubscriber(config.RabbitMQConfig{
		URL:            amqpURL,
		Exchange:       exchange,
		ReconnectDelay: 500 * time.Millisecond,
	}, []string{EventCatalogCleaned, EventRecommendationsReady}, func(ev Event) {
		mu.Lock()
		defer mu.Unlock()
		received = append(received, ev)
	}, logger.New("debug", &bytes.Buffer{}))

	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() {
		defer close(done)
		sub.Start(ctx)
	}()
	defer func() {
		cancel()
		<-done
	}()

	waitUntil(t, 10*time.Second, "suscriptor conectado a RabbitMQ", func() bool {
		return sub.Status() == StatusConnected
	})

	pubConn, err := amqp.Dial(amqpURL)
	if err != nil {
		t.Fatalf("no se pudo conectar publisher de test a RabbitMQ: %v", err)
	}
	defer pubConn.Close()
	pubCh, err := pubConn.Channel()
	if err != nil {
		t.Fatalf("no se pudo abrir canal publisher: %v", err)
	}
	defer pubCh.Close()

	publish := func(routingKey, body string) {
		t.Helper()
		if err := pubCh.PublishWithContext(ctx, exchange, routingKey, false, false, amqp.Publishing{
			ContentType:  "application/json",
			DeliveryMode: amqp.Persistent,
			Body:         []byte(body),
		}); err != nil {
			t.Fatalf("error publicando %s: %v", routingKey, err)
		}
	}

	publish(EventCatalogCleaned, `{"version":999,"type":"invalid"}`)
	publish(EventCatalogCleaned, `{"version":1,"type":"catalog.cleaned","payload":{"status":"done","data_version":"int-v1"}}`)
	publish(EventRecommendationsReady, `{"version":1,"type":"recommendations.ready","payload":{"version":"rec-1","dataVersion":"int-v1"}}`)

	waitUntil(t, 5*time.Second, "ambos eventos recibidos", func() bool {
		mu.Lock()
		defer mu.Unlock()
		return len(received) == 2
	})
}

func waitUntil(t *testing.T, timeout time.Duration, desc string, cond func() bool) {
	t.Helper()
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		if cond() {
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatalf("timeout esperando condición: %s", desc)
}
