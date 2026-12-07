//go:build integration

package messaging

import (
	"bytes"
	"context"
	"os"
	"testing"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/state"
)

func TestAMQPSubscriberRealRabbitMQIntegration(t *testing.T) {
	amqpURL := os.Getenv("TEST_RABBITMQ_URL")
	if amqpURL == "" {
		amqpURL = "amqp://starflix:starflix@127.0.0.1:5672/"
	}

	exchange := os.Getenv("TEST_RABBITMQ_EXCHANGE")
	if exchange == "" {
		exchange = "starflix.events"
	}

	store := state.NewStore()
	log := logger.New("debug", &bytes.Buffer{})
	sub := NewAMQPSubscriber(config.RabbitMQConfig{
		Mode:           config.RabbitMQModeAMQP,
		URL:            amqpURL,
		Exchange:       exchange,
		ReconnectDelay: 500 * time.Millisecond,
	}, store, log)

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

	// Esperar conexión activa contra RabbitMQ real.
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

	// Limpiar cola durable catalog.cleaned antes de publicar para verificar copia independiente.
	if _, err := pubCh.QueuePurge(QueueCatalogCleaned, false); err != nil {
		t.Fatalf("no se pudo purgar %s: %v", QueueCatalogCleaned, err)
	}

	// 1. Publicar mensaje malformado -> debe descartarse sin tumbar el consumidor.
	if err := pubCh.PublishWithContext(ctx, exchange, EventCatalogCleaned, false, false, amqp.Publishing{
		ContentType:  "application/json",
		DeliveryMode: amqp.Persistent,
		MessageId:    "int-bad-1",
		Body:         []byte(`{"version":999,"type":"invalid"}`),
	}); err != nil {
		t.Fatalf("error publicando mensaje malformado: %v", err)
	}

	// 2. Publicar catalog.cleaned válido.
	cleanPayload := []byte(`{"version":1,"type":"catalog.cleaned","occurredAt":"2026-12-07T18:00:00Z","payload":{"dataVersion":"int-v1","status":"done"}}`)
	if err := pubCh.PublishWithContext(ctx, exchange, EventCatalogCleaned, false, false, amqp.Publishing{
		ContentType:  "application/json",
		DeliveryMode: amqp.Persistent,
		MessageId:    "int-clean-1",
		Body:         cleanPayload,
	}); err != nil {
		t.Fatalf("error publicando catalog.cleaned: %v", err)
	}

	waitUntil(t, 5*time.Second, "estado indexing tras catalog.cleaned", func() bool {
		snap := store.Snapshot()
		return snap.State == state.LifecycleIndexing && snap.Features.Interactions && !snap.Features.Recommendations
	})

	// Verificar que la cola durable catalog.cleaned también recibió el mensaje (no fue robado a recommendation-service).
	qInfo, err := pubCh.QueueInspect(QueueCatalogCleaned)
	if err != nil {
		t.Fatalf("error inspeccionando cola durable %s: %v", QueueCatalogCleaned, err)
	}
	if qInfo.Messages < 1 {
		t.Fatalf("la cola durable %s debería conservar el mensaje para recommendation-service (messages=%d)", QueueCatalogCleaned, qInfo.Messages)
	}
	_, _ = pubCh.QueuePurge(QueueCatalogCleaned, false)

	// 3. Publicar recommendations.ready válido.
	recPayload := []byte(`{"version":1,"type":"recommendations.ready","occurredAt":"2026-12-07T18:01:00Z","payload":{"version":"rec-int-v1"}}`)
	if err := pubCh.PublishWithContext(ctx, exchange, EventRecommendationsReady, false, false, amqp.Publishing{
		ContentType:  "application/json",
		DeliveryMode: amqp.Persistent,
		MessageId:    "int-rec-1",
		Body:         recPayload,
	}); err != nil {
		t.Fatalf("error publicando recommendations.ready: %v", err)
	}

	waitUntil(t, 5*time.Second, "estado ready tras recommendations.ready", func() bool {
		snap := store.Snapshot()
		return snap.State == state.LifecycleReady && snap.Features.Recommendations && snap.Features.Interactions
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
