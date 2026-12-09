package validation

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/url"
	"strconv"
	"strings"
	"unicode/utf8"
)

const (
	MaxJSONBodyBytes = 64 << 10 // 64 KiB
	MinRating        = 1
	MaxRating        = 5
	MaxLimit         = 100
	MaxCommentRunes  = 2000
	MaxChatRunes     = 4000
	MinUserNumber    = 1
	MaxUserNumber    = 2000
)

// Error representa una violación de validación de borde que debe responderse con 400 BAD_USER_INPUT.
type Error struct {
	Message string
}

func (e *Error) Error() string {
	return e.Message
}

func newErr(msg string) error {
	return &Error{Message: msg}
}

var validAuditAnomalyTypes = map[string]struct{}{
	"duplicate_movie":        {},
	"invalid_year":           {},
	"invalid_runtime":        {},
	"invalid_genres":         {},
	"invalid_imdb_rating":    {},
	"title_whitespace":       {},
	"spam_review":            {},
	"invalid_review_user":    {},
	"invalid_review_rating":  {},
	"duplicate_movie_review": {},
	"invalid_date":           {},
	"orphan_review":          {},
	"duplicate_vote":         {},
	"llm_rating_inference":   {},
}

// ValidateUserID verifica que el identificador pertenezca estrictamente al rango usr_0001 a usr_2000.
func ValidateUserID(raw string) error {
	if len(raw) != 8 || !strings.HasPrefix(raw, "usr_") {
		return newErr("El identificador de usuario debe pertenecer al conjunto usr_0001 a usr_2000.")
	}
	digits := raw[4:]
	for i := 0; i < 4; i++ {
		if digits[i] < '0' || digits[i] > '9' {
			return newErr("El identificador de usuario debe pertenecer al conjunto usr_0001 a usr_2000.")
		}
	}
	num, err := strconv.Atoi(digits)
	if err != nil || num < MinUserNumber || num > MaxUserNumber {
		return newErr("El identificador de usuario debe pertenecer al conjunto usr_0001 a usr_2000.")
	}
	return nil
}

// ValidateObjectID verifica que el identificador tenga formato ObjectId hexadecimal de 24 caracteres.
func ValidateObjectID(raw string) error {
	if len(raw) != 24 {
		return newErr("El identificador de película debe ser un ObjectId hexadecimal de 24 caracteres.")
	}
	for i := 0; i < len(raw); i++ {
		c := raw[i]
		isHex := (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')
		if !isHex {
			return newErr("El identificador de película debe ser un ObjectId hexadecimal de 24 caracteres.")
		}
	}
	return nil
}

// PaginationOptions controla qué parámetros de paginación se validan en la query.
type PaginationOptions struct {
	AllowPage  bool
	AllowLimit bool
}

// ValidatePagination valida page (>= 1) y limit (1..100) cuando están presentes en la query string.
func ValidatePagination(query url.Values, opts PaginationOptions) error {
	if opts.AllowPage && query.Has("page") {
		raw := strings.TrimSpace(query.Get("page"))
		val, err := strconv.Atoi(raw)
		if err != nil || val < 1 {
			return newErr("El parámetro 'page' debe ser un número entero mayor o igual a 1.")
		}
	}
	if opts.AllowLimit && query.Has("limit") {
		raw := strings.TrimSpace(query.Get("limit"))
		val, err := strconv.Atoi(raw)
		if err != nil || val < 1 || val > MaxLimit {
			return newErr(fmt.Sprintf("El parámetro 'limit' debe ser un número entero entre 1 y %d.", MaxLimit))
		}
	}
	return nil
}

// ValidateMinRating valida minRating (entero 1..5) cuando está presente en la query string.
func ValidateMinRating(query url.Values) error {
	if !query.Has("minRating") {
		return nil
	}
	raw := strings.TrimSpace(query.Get("minRating"))
	val, err := strconv.Atoi(raw)
	if err != nil || val < MinRating || val > MaxRating {
		return newErr(fmt.Sprintf("El parámetro 'minRating' debe ser un número entero entre %d y %d.", MinRating, MaxRating))
	}
	return nil
}

// ValidateAuditType verifica que el filtro de anomalía de auditoría pertenezca al enum permitido.
func ValidateAuditType(raw string) error {
	trimmed := strings.TrimSpace(raw)
	if trimmed == "" {
		return nil
	}
	if _, ok := validAuditAnomalyTypes[trimmed]; !ok {
		return newErr("El parámetro 'type' no corresponde a un tipo de anomalía de auditoría válido.")
	}
	return nil
}

type interactionPayload struct {
	MovieID string `json:"movie_id"`
	UserID  string `json:"user_id"`
	Rating  *int   `json:"rating"`
	Comment string `json:"comment"`
}

// ValidateInteractionBody valida el cuerpo JSON de POST /api/interactions y devuelve el payload normalizado.
func ValidateInteractionBody(r io.Reader) ([]byte, error) {
	raw, err := readLimitedJSON(r, MaxJSONBodyBytes)
	if err != nil {
		return nil, err
	}

	var payload interactionPayload
	if err := decodeSingleJSONObject(raw, &payload); err != nil {
		return nil, err
	}

	if err := ValidateObjectID(payload.MovieID); err != nil {
		return nil, err
	}
	if err := ValidateUserID(payload.UserID); err != nil {
		return nil, err
	}
	if payload.Rating == nil || *payload.Rating < MinRating || *payload.Rating > MaxRating {
		return nil, newErr("La calificación ('rating') debe ser un número entero entre 1 y 5.")
	}

	comment := strings.TrimSpace(payload.Comment)
	if utf8.RuneCountInString(comment) > MaxCommentRunes {
		return nil, newErr(fmt.Sprintf("El comentario no puede superar los %d caracteres.", MaxCommentRunes))
	}

	normalized := struct {
		MovieID string `json:"movie_id"`
		UserID  string `json:"user_id"`
		Rating  int    `json:"rating"`
		Comment string `json:"comment"`
	}{
		MovieID: payload.MovieID,
		UserID:  payload.UserID,
		Rating:  *payload.Rating,
		Comment: comment,
	}

	out, err := json.Marshal(normalized)
	if err != nil {
		return nil, newErr("No se pudo procesar el cuerpo JSON de la interacción.")
	}
	return out, nil
}

type translateProbe struct {
	Text           *string  `json:"text"`
	Texts          []string `json:"texts"`
	TargetLanguage string   `json:"targetLanguage"`
	TargetLangAlt  string   `json:"target_language"`
	Language       string   `json:"language"`
}

// ValidateTranslateBody valida los campos esenciales de POST /api/ai/translate preservando el JSON original.
func ValidateTranslateBody(r io.Reader) ([]byte, error) {
	raw, err := readLimitedJSON(r, MaxJSONBodyBytes)
	if err != nil {
		return nil, err
	}

	var probe translateProbe
	if err := decodeSingleJSONObject(raw, &probe); err != nil {
		return nil, err
	}

	lang := firstNonEmpty(probe.TargetLanguage, probe.TargetLangAlt, probe.Language)
	if lang == "" {
		return nil, newErr("Debe especificar el idioma destino ('targetLanguage' o 'language').")
	}

	hasText := probe.Text != nil && strings.TrimSpace(*probe.Text) != ""
	hasTexts := len(probe.Texts) > 0
	if !hasText && !hasTexts {
		return nil, newErr("Debe enviar al menos un texto no vacío para traducir ('text' o 'texts').")
	}
	if hasTexts {
		for _, item := range probe.Texts {
			if strings.TrimSpace(item) == "" {
				return nil, newErr("Todos los elementos de 'texts' deben ser cadenas no vacías.")
			}
		}
	}

	return raw, nil
}

type chatProbe struct {
	Message   string `json:"message"`
	UserID    string `json:"userId"`
	UserIDAlt string `json:"user_id"`
}

// ValidateChatBody valida los campos esenciales de POST /api/ai/chat preservando el JSON original.
func ValidateChatBody(r io.Reader) ([]byte, error) {
	raw, err := readLimitedJSON(r, MaxJSONBodyBytes)
	if err != nil {
		return nil, err
	}

	var probe chatProbe
	if err := decodeSingleJSONObject(raw, &probe); err != nil {
		return nil, err
	}

	msg := strings.TrimSpace(probe.Message)
	if msg == "" {
		return nil, newErr("El campo 'message' es obligatorio y no puede estar vacío.")
	}
	if utf8.RuneCountInString(msg) > MaxChatRunes {
		return nil, newErr(fmt.Sprintf("El mensaje no puede superar los %d caracteres.", MaxChatRunes))
	}

	if uid := firstNonEmpty(probe.UserID, probe.UserIDAlt); uid != "" {
		if err := ValidateUserID(uid); err != nil {
			return nil, err
		}
	}

	return raw, nil
}

func readLimitedJSON(r io.Reader, maxBytes int64) ([]byte, error) {
	if r == nil {
		return nil, newErr("El cuerpo de la solicitud JSON es obligatorio.")
	}
	limited := io.LimitReader(r, maxBytes+1)
	raw, err := io.ReadAll(limited)
	if err != nil {
		return nil, newErr("No se pudo leer el cuerpo de la solicitud.")
	}
	if int64(len(raw)) > maxBytes {
		return nil, newErr("El cuerpo de la solicitud excede el tamaño máximo permitido.")
	}
	trimmed := bytes.TrimSpace(raw)
	if len(trimmed) == 0 {
		return nil, newErr("El cuerpo de la solicitud JSON no puede estar vacío.")
	}
	return trimmed, nil
}

func decodeSingleJSONObject(raw []byte, dst any) error {
	if len(raw) == 0 || raw[0] != '{' {
		return newErr("El cuerpo de la solicitud debe ser un objeto JSON válido.")
	}

	dec := json.NewDecoder(bytes.NewReader(raw))
	if err := dec.Decode(dst); err != nil {
		return newErr("El cuerpo de la solicitud contiene JSON inválido o tipos de datos incorrectos.")
	}
	if err := dec.Decode(&struct{}{}); !errors.Is(err, io.EOF) {
		return newErr("El cuerpo de la solicitud debe contener un único objeto JSON.")
	}
	return nil
}

func firstNonEmpty(values ...string) string {
	for _, v := range values {
		if trimmed := strings.TrimSpace(v); trimmed != "" {
			return trimmed
		}
	}
	return ""
}
