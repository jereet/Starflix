package validation

import (
	"encoding/json"
	"errors"
	"net/url"
	"strings"
	"testing"
)

func assertValidationError(t *testing.T, err error) {
	t.Helper()
	if err == nil {
		t.Fatal("esperaba error de validación, obtuvo nil")
	}
	var vErr *Error
	if !errors.As(err, &vErr) {
		t.Errorf("esperaba *validation.Error, obtuvo %T (%v)", err, err)
	}
}

func TestValidateUserID(t *testing.T) {
	tests := []struct {
		name    string
		id      string
		wantErr bool
	}{
		{name: "límite inferior válido", id: "usr_0001", wantErr: false},
		{name: "intermedio válido", id: "usr_0420", wantErr: false},
		{name: "límite superior válido", id: "usr_2000", wantErr: false},
		{name: "vacío", id: "", wantErr: true},
		{name: "anómalo usr_0000", id: "usr_0000", wantErr: true},
		{name: "fuera de rango superior usr_2001", id: "usr_2001", wantErr: true},
		{name: "muy fuera de rango usr_9999", id: "usr_9999", wantErr: true},
		{name: "menos de 4 dígitos", id: "usr_1", wantErr: true},
		{name: "más de 4 dígitos", id: "usr_00001", wantErr: true},
		{name: "mayúsculas", id: "USR_0001", wantErr: true},
		{name: "con espacios", id: "usr_0001 ", wantErr: true},
		{name: "no numérico", id: "usr_00ab", wantErr: true},
		{name: "texto arbitrario", id: "admin", wantErr: true},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			err := ValidateUserID(tc.id)
			if tc.wantErr {
				assertValidationError(t, err)
			} else if err != nil {
				t.Fatalf("no esperaba error para %q, obtuvo: %v", tc.id, err)
			}
		})
	}
}

func TestValidateObjectID(t *testing.T) {
	tests := []struct {
		name    string
		id      string
		wantErr bool
	}{
		{name: "24 hex minúsculas", id: "64f000000000000000000001", wantErr: false},
		{name: "24 hex mayúsculas", id: "573A13C5F29313CAABD6EE61", wantErr: false},
		{name: "vacío", id: "", wantErr: true},
		{name: "23 caracteres", id: "64f00000000000000000001", wantErr: true},
		{name: "25 caracteres", id: "64f0000000000000000000001", wantErr: true},
		{name: "carácter no hex", id: "64f00000000000000000000z", wantErr: true},
		{name: "slug en lugar de id", id: "blade-runner", wantErr: true},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			err := ValidateObjectID(tc.id)
			if tc.wantErr {
				assertValidationError(t, err)
			} else if err != nil {
				t.Fatalf("no esperaba error para %q, obtuvo: %v", tc.id, err)
			}
		})
	}
}

func TestValidatePagination(t *testing.T) {
	both := PaginationOptions{AllowPage: true, AllowLimit: true}
	limitOnly := PaginationOptions{AllowPage: false, AllowLimit: true}

	tests := []struct {
		name    string
		raw     string
		opts    PaginationOptions
		wantErr bool
	}{
		{name: "sin parámetros", raw: "", opts: both, wantErr: false},
		{name: "válidos estándar", raw: "page=1&limit=12", opts: both, wantErr: false},
		{name: "límite máximo válido", raw: "page=50&limit=100", opts: both, wantErr: false},
		{name: "solo limit válido", raw: "limit=50", opts: limitOnly, wantErr: false},
		{name: "page cero", raw: "page=0", opts: both, wantErr: true},
		{name: "page negativo", raw: "page=-2", opts: both, wantErr: true},
		{name: "page no numérico", raw: "page=abc", opts: both, wantErr: true},
		{name: "page vacío presente", raw: "page=", opts: both, wantErr: true},
		{name: "limit cero", raw: "limit=0", opts: both, wantErr: true},
		{name: "limit sobre 100", raw: "limit=101", opts: both, wantErr: true},
		{name: "limit decimal", raw: "limit=10.5", opts: both, wantErr: true},
		{name: "limit negativo en users", raw: "limit=-5", opts: limitOnly, wantErr: true},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			q, err := url.ParseQuery(tc.raw)
			if err != nil {
				t.Fatalf("query de test inválida: %v", err)
			}
			err = ValidatePagination(q, tc.opts)
			if tc.wantErr {
				assertValidationError(t, err)
			} else if err != nil {
				t.Fatalf("no esperaba error para %q, obtuvo: %v", tc.raw, err)
			}
		})
	}
}

func TestValidateMinRating(t *testing.T) {
	for raw, wantErr := range map[string]bool{
		"":            false,
		"minRating=1": false,
		"minRating=5": false,
		"minRating=0": true,
		"minRating=6": true,
		"minRating=":  true,
		"minRating=x": true,
	} {
		q, _ := url.ParseQuery(raw)
		err := ValidateMinRating(q)
		if wantErr {
			assertValidationError(t, err)
		} else if err != nil {
			t.Fatalf("no esperaba error para %q, obtuvo: %v", raw, err)
		}
	}
}

func TestValidateAuditType(t *testing.T) {
	validTypes := []string{
		"",
		"duplicate_movie",
		"invalid_year",
		"invalid_runtime",
		"invalid_genres",
		"invalid_imdb_rating",
		"title_whitespace",
		"spam_review",
		"invalid_review_user",
		"invalid_review_rating",
		"duplicate_movie_review",
		"invalid_date",
		"orphan_review",
		"duplicate_vote",
		"llm_rating_inference",
	}

	for _, vt := range validTypes {
		if err := ValidateAuditType(vt); err != nil {
			t.Errorf("esperaba válido para %q, obtuvo error: %v", vt, err)
		}
	}

	for _, invalid := range []string{"unknown_anomaly", "SPAM_REVIEW", "drop_table", "reassigned_review"} {
		assertValidationError(t, ValidateAuditType(invalid))
	}
}

func TestValidateInteractionBody(t *testing.T) {
	t.Run("payload completo normaliza comentario", func(t *testing.T) {
		in := `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":5,"comment":"  Gran película!  "}`
		out, err := ValidateInteractionBody(strings.NewReader(in))
		if err != nil {
			t.Fatalf("no esperaba error, obtuvo: %v", err)
		}

		var decoded map[string]any
		if err := json.Unmarshal(out, &decoded); err != nil {
			t.Fatalf("JSON normalizado inválido: %v", err)
		}
		if decoded["comment"] != "Gran película!" {
			t.Errorf("comment = %v, esperaba %q", decoded["comment"], "Gran película!")
		}
		if decoded["rating"] != float64(5) {
			t.Errorf("rating = %v, esperaba 5", decoded["rating"])
		}
	})

	t.Run("comentario opcional omitido", func(t *testing.T) {
		in := `{"movie_id":"64f000000000000000000001","user_id":"usr_2000","rating":1}`
		out, err := ValidateInteractionBody(strings.NewReader(in))
		if err != nil {
			t.Fatalf("no esperaba error sin comment, obtuvo: %v", err)
		}
		if !strings.Contains(string(out), `"comment":""`) {
			t.Errorf("esperaba comment vacío normalizado en %s", string(out))
		}
	})

	invalidCases := []struct {
		name string
		body string
	}{
		{name: "body vacío", body: ""},
		{name: "no es objeto JSON", body: `[1,2,3]`},
		{name: "JSON truncado", body: `{"movie_id":"64f000000000000000000001"`},
		{name: "objetos JSON múltiples", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":4}{}`},
		{name: "rating menor a 1", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":0}`},
		{name: "rating mayor a 5", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":6}`},
		{name: "rating decimal", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":3.5}`},
		{name: "rating string", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":"4"}`},
		{name: "rating faltante", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0001"}`},
		{name: "user_id usr_0000", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0000","rating":4}`},
		{name: "user_id usr_2001", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_2001","rating":4}`},
		{name: "movie_id inválido", body: `{"movie_id":"invalido","user_id":"usr_0001","rating":4}`},
		{name: "comentario demasiado largo", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":4,"comment":"` + strings.Repeat("á", MaxCommentRunes+1) + `"}`},
		{name: "body excede límite de bytes", body: `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":4,"extra":"` + strings.Repeat("x", MaxJSONBodyBytes) + `"}`},
	}

	for _, tc := range invalidCases {
		t.Run(tc.name, func(t *testing.T) {
			_, err := ValidateInteractionBody(strings.NewReader(tc.body))
			assertValidationError(t, err)
		})
	}
}

func TestValidateTranslateBody(t *testing.T) {
	validCases := []string{
		`{"text":"A blade runner must pursue replicants.","targetLanguage":"es"}`,
		`{"texts":["Plot 1","Review 2"],"language":"fr","preserveTitle":true}`,
		`{"text":"Hello","target_language":"pt"}`,
	}
	for _, body := range validCases {
		out, err := ValidateTranslateBody(strings.NewReader(body))
		if err != nil {
			t.Errorf("esperaba válido para %s, obtuvo error: %v", body, err)
		}
		if string(out) != body {
			t.Errorf("debe preservar el JSON original validado: got %s, want %s", string(out), body)
		}
	}

	invalidCases := []struct {
		name string
		body string
	}{
		{name: "vacío", body: ""},
		{name: "sin idioma", body: `{"text":"Hello world"}`},
		{name: "sin texto ni texts", body: `{"targetLanguage":"es"}`},
		{name: "text solo espacios", body: `{"text":"   ","targetLanguage":"es"}`},
		{name: "texts con elemento vacío", body: `{"texts":["ok","  "],"targetLanguage":"es"}`},
		{name: "JSON inválido", body: `{bad}`},
	}
	for _, tc := range invalidCases {
		t.Run(tc.name, func(t *testing.T) {
			_, err := ValidateTranslateBody(strings.NewReader(tc.body))
			assertValidationError(t, err)
		})
	}
}

func TestValidateChatBody(t *testing.T) {
	validCases := []string{
		`{"message":"Recomiéndame ciencia ficción de los 90"}`,
		`{"message":"¿Qué tienen en común Inception e Interstellar?","userId":"usr_0042","history":[]}`,
		`{"message":"Hola","user_id":"usr_2000"}`,
	}
	for _, body := range validCases {
		out, err := ValidateChatBody(strings.NewReader(body))
		if err != nil {
			t.Errorf("esperaba válido para %s, obtuvo error: %v", body, err)
		}
		if string(out) != body {
			t.Errorf("debe preservar el JSON original validado: got %s, want %s", string(out), body)
		}
	}

	invalidCases := []struct {
		name string
		body string
	}{
		{name: "vacío", body: ""},
		{name: "message ausente", body: `{"userId":"usr_0001"}`},
		{name: "message solo espacios", body: `{"message":"   "}`},
		{name: "message demasiado largo", body: `{"message":"` + strings.Repeat("a", MaxChatRunes+1) + `"}`},
		{name: "userId fuera de rango", body: `{"message":"hola","userId":"usr_0000"}`},
		{name: "user_id fuera de rango", body: `{"message":"hola","user_id":"usr_2001"}`},
	}
	for _, tc := range invalidCases {
		t.Run(tc.name, func(t *testing.T) {
			_, err := ValidateChatBody(strings.NewReader(tc.body))
			assertValidationError(t, err)
		})
	}
}
