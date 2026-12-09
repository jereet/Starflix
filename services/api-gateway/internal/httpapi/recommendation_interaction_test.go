package httpapi

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/proxy"
)

func newRecInteractionRouter(t *testing.T, recURL, interactionURL string, timeout time.Duration) http.Handler {
	t.Helper()
	if timeout <= 0 {
		timeout = 2 * time.Second
	}
	log := logger.New("debug", &bytes.Buffer{})
	proxyClient := proxy.NewClient(proxy.ClientOptions{
		Upstreams: config.UpstreamsConfig{
			RecommendationURL: recURL,
			InteractionURL:    interactionURL,
			DefaultTimeout:    timeout,
			AITimeout:         5 * time.Second,
		},
		Logger: log,
	})
	return NewRouter(RouterDeps{
		Logger:         log,
		Proxy:          proxyClient,
		RabbitMQStatus: func() string { return "connected" },
	})
}

func TestRecommendationRoutes(t *testing.T) {
	const validMovieID = "64f000000000000000000001"
	var hits atomic.Int32
	var gotPath string
	var gotQuery url.Values
	var returnLocked atomic.Bool

	recServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		gotPath = r.URL.Path
		gotQuery = r.URL.Query()
		w.Header().Set("Content-Type", "application/json")

		if returnLocked.Load() {
			w.WriteHeader(http.StatusLocked)
			_, _ = w.Write([]byte(`{"error":{"code":"RECOMMENDATIONS_INDEXING","message":"El recomendador aún está indexando."}}`))
			return
		}

		w.WriteHeader(http.StatusOK)
		if r.URL.Path == "/internal/recommendations" {
			_, _ = w.Write([]byte(`{"items":[],"strategy":"personalized","userId":"usr_0042"}`))
			return
		}
		_, _ = w.Write([]byte(`{"items":[],"movieId":"` + validMovieID + `"}`))
	}))

	router := newRecInteractionRouter(t, recServer.URL, "http://127.0.0.1:1", 2*time.Second)

	t.Run("GET /api/recommendations con userId válido", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/recommendations?userId=usr_0042", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
		if gotPath != "/internal/recommendations" || gotQuery.Get("userId") != "usr_0042" {
			t.Errorf("upstream recibió path=%q query=%v", gotPath, gotQuery)
		}
	})

	t.Run("GET /api/recommendations sin userId deriva para baseline", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/recommendations", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
		if gotPath != "/internal/recommendations" || gotQuery.Has("userId") {
			t.Errorf("upstream recibió path=%q query=%v, esperaba sin userId", gotPath, gotQuery)
		}
	})

	t.Run("GET /api/recommendations reenvía limit y rechaza limit inválido", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/recommendations?limit=30", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusOK || gotQuery.Get("limit") != "30" {
			t.Fatalf("status = %d query=%v, esperaba 200 con limit=30", rec.Code, gotQuery)
		}

		before := hits.Load()
		for _, target := range []string{"/api/recommendations?limit=0", "/api/recommendations?limit=abc", "/api/recommendations?limit=101"} {
			req := httptest.NewRequest(http.MethodGet, target, nil)
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)
			if rec.Code != http.StatusBadRequest {
				t.Errorf("%s: status = %d, esperaba 400", target, rec.Code)
			}
		}
		if hits.Load() != before {
			t.Errorf("upstream recibió llamadas ante limit inválido")
		}
	})

	t.Run("GET /api/recommendations rechaza userId inválido en el borde sin llamar upstream", func(t *testing.T) {
		before := hits.Load()
		for _, target := range []string{
			"/api/recommendations?userId=",
			"/api/recommendations?userId=usr_0000",
			"/api/recommendations?userId=usr_2001",
			"/api/recommendations?userId=admin",
		} {
			req := httptest.NewRequest(http.MethodGet, target, nil)
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != http.StatusBadRequest {
				t.Errorf("%s: status = %d, esperaba 400", target, rec.Code)
			}
		}
		if hits.Load() != before {
			t.Errorf("upstream recibió %d llamadas ante userId inválidos", hits.Load()-before)
		}
	})

	t.Run("GET /api/movies/{id}/similar válido y malformado", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/movies/"+validMovieID+"/similar", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
		if gotPath != "/internal/movies/"+validMovieID+"/similar" {
			t.Errorf("path = %q", gotPath)
		}

		before := hits.Load()
		badReq := httptest.NewRequest(http.MethodGet, "/api/movies/invalido/similar", nil)
		badRec := httptest.NewRecorder()
		router.ServeHTTP(badRec, badReq)

		if badRec.Code != http.StatusBadRequest {
			t.Fatalf("status = %d, esperaba 400", badRec.Code)
		}
		if hits.Load() != before {
			t.Error("no debía llamar al upstream con movieId inválido")
		}
	})

	t.Run("propaga 423 Locked cuando recomendador está indexando", func(t *testing.T) {
		returnLocked.Store(true)
		defer returnLocked.Store(false)

		req := httptest.NewRequest(http.MethodGet, "/api/recommendations?userId=usr_0001", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusLocked {
			t.Fatalf("status = %d, esperaba 423", rec.Code)
		}
		var errResp ErrorResponse
		if err := json.Unmarshal(rec.Body.Bytes(), &errResp); err != nil {
			t.Fatalf("JSON 423 inválido: %v", err)
		}
		if errResp.Error.Code != "RECOMMENDATIONS_INDEXING" {
			t.Errorf("code = %q, esperaba RECOMMENDATIONS_INDEXING", errResp.Error.Code)
		}
	})

	recServer.Close()

	t.Run("recommendation-service caído responde 503", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/recommendations?userId=usr_0001", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusServiceUnavailable {
			t.Fatalf("status = %d, esperaba 503", rec.Code)
		}
		var errResp ErrorResponse
		if err := json.Unmarshal(rec.Body.Bytes(), &errResp); err != nil {
			t.Fatalf("JSON 503 inválido: %v", err)
		}
		if errResp.Error.Code != CodeUpstreamUnavailable {
			t.Errorf("code = %q, esperaba %q", errResp.Error.Code, CodeUpstreamUnavailable)
		}
	})
}

func TestInteractionRoute(t *testing.T) {
	var hits atomic.Int32
	var gotPath string
	var gotBody string
	var returnLocked atomic.Bool

	interactionServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		gotPath = r.URL.Path
		b, _ := io.ReadAll(r.Body)
		gotBody = string(b)
		w.Header().Set("Content-Type", "application/json")

		if returnLocked.Load() {
			w.WriteHeader(http.StatusLocked)
			_, _ = w.Write([]byte(`{"error":{"code":"SYSTEM_NOT_READY","message":"El catálogo todavía se está curando."}}`))
			return
		}

		w.WriteHeader(http.StatusAccepted)
		_, _ = w.Write([]byte(`{"interactionId":"int_123","status":"queued"}`))
	}))

	router := newRecInteractionRouter(t, "http://127.0.0.1:1", interactionServer.URL, 2*time.Second)

	t.Run("POST /api/interactions válido propaga 202 Accepted y normaliza comentario", func(t *testing.T) {
		payload := `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":5,"comment":"  Excelente  "}`
		req := httptest.NewRequest(http.MethodPost, "/api/interactions", strings.NewReader(payload))
		req.Header.Set("Content-Type", "application/json")
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusAccepted {
			t.Fatalf("status = %d, esperaba 202 (body: %s)", rec.Code, rec.Body.String())
		}
		if gotPath != "/internal/interactions" {
			t.Errorf("path = %q, esperaba /internal/interactions", gotPath)
		}
		if !strings.Contains(gotBody, `"comment":"Excelente"`) {
			t.Errorf("body enviado al upstream no normalizado: %s", gotBody)
		}
	})

	t.Run("POST /api/interactions propaga 423 Locked durante curación", func(t *testing.T) {
		returnLocked.Store(true)
		defer returnLocked.Store(false)

		payload := `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":4}`
		req := httptest.NewRequest(http.MethodPost, "/api/interactions", strings.NewReader(payload))
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusLocked {
			t.Fatalf("status = %d, esperaba 423", rec.Code)
		}
	})

	t.Run("POST /api/interactions rechaza voto fuera de rango y usuario inválido en el borde", func(t *testing.T) {
		before := hits.Load()
		invalidPayloads := []string{
			`{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":0}`,
			`{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":6}`,
			`{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":3.5}`,
			`{"movie_id":"64f000000000000000000001","user_id":"usr_0000","rating":4}`,
			`{"movie_id":"64f000000000000000000001","user_id":"usr_9999","rating":4}`,
			`{"movie_id":"malformado","user_id":"usr_0001","rating":4}`,
		}
		for _, body := range invalidPayloads {
			req := httptest.NewRequest(http.MethodPost, "/api/interactions", strings.NewReader(body))
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != http.StatusBadRequest {
				t.Errorf("body %s: status = %d, esperaba 400", body, rec.Code)
			}
			var errResp ErrorResponse
			if err := json.Unmarshal(rec.Body.Bytes(), &errResp); err != nil {
				t.Fatalf("JSON 400 inválido: %v", err)
			}
			if errResp.Error.Code != CodeBadUserInput {
				t.Errorf("code = %q, esperaba %q", errResp.Error.Code, CodeBadUserInput)
			}
		}
		if hits.Load() != before {
			t.Errorf("interaction-service recibió %d llamadas ante entradas inválidas", hits.Load()-before)
		}
	})

	interactionServer.Close()

	t.Run("interaction-service caído responde 503", func(t *testing.T) {
		payload := `{"movie_id":"64f000000000000000000001","user_id":"usr_0001","rating":4}`
		req := httptest.NewRequest(http.MethodPost, "/api/interactions", strings.NewReader(payload))
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusServiceUnavailable {
			t.Fatalf("status = %d, esperaba 503", rec.Code)
		}
	})
}

func TestInteractionGetRoute(t *testing.T) {
	const movieID = "64f000000000000000000001"
	var hits atomic.Int32
	var gotMethod, gotPath string
	var gotQuery url.Values
	var returnLocked atomic.Bool

	interactionServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		gotMethod = r.Method
		gotPath = r.URL.Path
		gotQuery = r.URL.Query()
		w.Header().Set("Content-Type", "application/json")

		if returnLocked.Load() {
			w.Header().Set("Retry-After", "10")
			w.WriteHeader(http.StatusLocked)
			_, _ = w.Write([]byte(`{"error":{"code":"SYSTEM_NOT_READY","message":"Las interacciones todavía no están habilitadas."}}`))
			return
		}
		_, _ = w.Write([]byte(`{"review":null}`))
	}))
	defer interactionServer.Close()

	router := newRecInteractionRouter(t, "http://127.0.0.1:1", interactionServer.URL, 2*time.Second)

	t.Run("reenvía movieId y userId a GET /internal/interactions", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/interactions?movieId="+movieID+"&userId=usr_0042&extra=1", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200 (body: %s)", rec.Code, rec.Body.String())
		}
		if gotMethod != http.MethodGet || gotPath != "/internal/interactions" {
			t.Errorf("upstream = %s %s, esperaba GET /internal/interactions", gotMethod, gotPath)
		}
		if gotQuery.Get("movieId") != movieID || gotQuery.Get("userId") != "usr_0042" || gotQuery.Has("extra") {
			t.Errorf("query reenviada inesperada: %v", gotQuery)
		}
		if strings.TrimSpace(rec.Body.String()) != `{"review":null}` {
			t.Errorf("body = %s", rec.Body.String())
		}
	})

	t.Run("propaga 423 con Retry-After", func(t *testing.T) {
		returnLocked.Store(true)
		defer returnLocked.Store(false)

		req := httptest.NewRequest(http.MethodGet, "/api/interactions?movieId="+movieID+"&userId=usr_0001", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusLocked {
			t.Fatalf("status = %d, esperaba 423", rec.Code)
		}
		if got := rec.Header().Get("Retry-After"); got != "10" {
			t.Errorf("Retry-After = %q, esperaba 10", got)
		}
	})

	t.Run("rechaza parámetros faltantes o malformados en el borde", func(t *testing.T) {
		before := hits.Load()
		for _, target := range []string{
			"/api/interactions",
			"/api/interactions?movieId=" + movieID,
			"/api/interactions?userId=usr_0001",
			"/api/interactions?movieId=malformado&userId=usr_0001",
			"/api/interactions?movieId=" + movieID + "&userId=usr_9999",
		} {
			req := httptest.NewRequest(http.MethodGet, target, nil)
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != http.StatusBadRequest {
				t.Errorf("%s: status = %d, esperaba 400", target, rec.Code)
			}
		}
		if hits.Load() != before {
			t.Errorf("interaction-service recibió %d llamadas ante entradas inválidas", hits.Load()-before)
		}
	})
}

func TestRecommendationLockedPropagatesRetryAfter(t *testing.T) {
	recServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Retry-After", "10")
		w.WriteHeader(http.StatusLocked)
		_, _ = w.Write([]byte(`{"error":{"code":"RECOMMENDATIONS_INDEXING","message":"El recomendador aún está indexando."}}`))
	}))
	defer recServer.Close()

	router := newRecInteractionRouter(t, recServer.URL, "http://127.0.0.1:1", 2*time.Second)
	req := httptest.NewRequest(http.MethodGet, "/api/recommendations?userId=usr_0001", nil)
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, req)

	if rec.Code != http.StatusLocked {
		t.Fatalf("status = %d, esperaba 423", rec.Code)
	}
	if got := rec.Header().Get("Retry-After"); got != "10" {
		t.Errorf("Retry-After = %q, esperaba 10", got)
	}
}
