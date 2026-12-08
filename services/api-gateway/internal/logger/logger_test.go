package logger

import (
	"bytes"
	"encoding/json"
	"testing"
)

func TestNewJSONLoggerRespectsLevel(t *testing.T) {
	var buf bytes.Buffer
	log := New("warn", &buf)

	log.Info("mensaje info filtrado")
	if buf.Len() != 0 {
		t.Fatalf("no esperaba salida para nivel info con logger en warn, obtuvo: %s", buf.String())
	}

	log.Warn("advertencia visible", "service", "api-gateway")
	if buf.Len() == 0 {
		t.Fatal("esperaba salida JSON para nivel warn")
	}

	var entry map[string]any
	if err := json.Unmarshal(buf.Bytes(), &entry); err != nil {
		t.Fatalf("salida del logger no es JSON válido: %v (raw: %s)", err, buf.String())
	}
	if entry["level"] != "WARN" {
		t.Errorf("level = %v, esperaba WARN", entry["level"])
	}
	if entry["msg"] != "advertencia visible" {
		t.Errorf("msg = %v, esperaba %q", entry["msg"], "advertencia visible")
	}
	if entry["service"] != "api-gateway" {
		t.Errorf("service = %v, esperaba %q", entry["service"], "api-gateway")
	}
}
