package httpapi

import (
	"bytes"
	"encoding/json"
	"net/http"
)

const (
	CodeBadUserInput        = "BAD_USER_INPUT"
	CodeRouteNotFound       = "ROUTE_NOT_FOUND"
	CodeMethodNotAllowed    = "METHOD_NOT_ALLOWED"
	CodeUpstreamUnavailable = "UPSTREAM_UNAVAILABLE"
	CodeInternalError       = "INTERNAL_ERROR"
)

const contentTypeJSON = "application/json; charset=utf-8"

// ErrorDetail describe un error en el formato uniforme de la plataforma.
type ErrorDetail struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

// ErrorResponse envuelve un ErrorDetail bajo la clave "error".
type ErrorResponse struct {
	Error ErrorDetail `json:"error"`
}

// WriteJSON serializa payload a JSON antes de escribir cabeceras y lo envía con el status indicado.
func WriteJSON(w http.ResponseWriter, status int, payload any) {
	var buf bytes.Buffer
	enc := json.NewEncoder(&buf)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(payload); err != nil {
		w.Header().Set("Content-Type", contentTypeJSON)
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte(`{"error":{"code":"INTERNAL_ERROR","message":"Error interno al serializar la respuesta."}}` + "\n"))
		return
	}

	w.Header().Set("Content-Type", contentTypeJSON)
	w.WriteHeader(status)
	_, _ = w.Write(buf.Bytes())
}

// WriteError responde un error controlado usando el sobre JSON uniforme.
func WriteError(w http.ResponseWriter, status int, code, message string) {
	WriteJSON(w, status, ErrorResponse{
		Error: ErrorDetail{
			Code:    code,
			Message: message,
		},
	})
}
