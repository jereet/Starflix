package queue

import (
	"context"
	"encoding/json"
	"os"
	"testing"
	"time"

	amqp "github.com/rabbitmq/amqp091-go"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

// TestPublishIntegration is skipped unless RABBITMQ_URL points to a broker.
func TestPublishIntegration(t *testing.T) {
	url := os.Getenv("RABBITMQ_URL")
	if url == "" {
		t.Skip("RABBITMQ_URL is not set")
	}

	manager := NewManager(url, 3*time.Second, testLogger())
	ctx, cancel := context.WithCancel(context.Background())
	go manager.Run(ctx)

	defer func() {
		cancel()
		manager.Wait()
	}()

	deadline := time.Now().Add(10 * time.Second)
	for !manager.Healthy() {
		if time.Now().After(deadline) {
			t.Fatal("rabbitmq did not become healthy")
		}
		time.Sleep(50 * time.Millisecond)
	}

	conn, err := amqp.Dial(url)
	if err != nil {
		t.Fatalf("dial test connection: %v", err)
	}
	defer conn.Close()

	channel, err := conn.Channel()
	if err != nil {
		t.Fatalf("open test channel: %v", err)
	}
	defer channel.Close()

	testQueue, err := channel.QueueDeclare("", false, true, true, false, nil)
	if err != nil {
		t.Fatalf("declare test queue: %v", err)
	}
	if err := channel.QueueBind(testQueue.Name, RoutingKeyReceived, ExchangeName, false, nil); err != nil {
		t.Fatalf("bind test queue: %v", err)
	}

	messages, err := channel.Consume(testQueue.Name, "", true, true, false, false, nil)
	if err != nil {
		t.Fatalf("consume test queue: %v", err)
	}

	event := interaction.NewEvent(interaction.Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
	}, "int_integration", time.Now())

	if err := manager.Publish(ctx, event); err != nil {
		t.Fatalf("Publish() error = %v", err)
	}

	select {
	case message := <-messages:
		if message.MessageId != "int_integration" {
			t.Errorf("MessageId = %q, want int_integration", message.MessageId)
		}
		if message.DeliveryMode != amqp.Persistent {
			t.Errorf("DeliveryMode = %d, want %d", message.DeliveryMode, amqp.Persistent)
		}
		if message.ContentType != "application/json" {
			t.Errorf("ContentType = %q, want application/json", message.ContentType)
		}
		if message.Type != interaction.EventTypeReceived {
			t.Errorf("Type = %q, want %q", message.Type, interaction.EventTypeReceived)
		}

		var decoded interaction.Event
		if err := json.Unmarshal(message.Body, &decoded); err != nil {
			t.Fatalf("decode message: %v", err)
		}
		if decoded.Payload.InteractionID != "int_integration" {
			t.Errorf("payload interaction id = %q", decoded.Payload.InteractionID)
		}
		if decoded.Payload.MovieID != "507f1f77bcf86cd799439011" {
			t.Errorf("payload movie id = %q", decoded.Payload.MovieID)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("timed out waiting for the published message")
	}
}
