package httpapi

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/url"
	"sync/atomic"
	"testing"
	"time"

	"starflix/api-gateway/internal/config"
	"starflix/api-gateway/internal/logger"
	"starflix/api-gateway/internal/proxy"
)

func newCatalogTestRouter(t *testing.T, catalogURL string) http.Handler {
	t.Helper()
	log := logger.New("debug", &bytes.Buffer{})
	proxyClient := proxy.NewClient(proxy.ClientOptions{
		Upstreams: config.UpstreamsConfig{
			CatalogURL:     catalogURL,
			DefaultTimeout: 2 * time.Second,
			AITimeout:      5 * time.Second,
		},
		Logger: log,
	})
	return NewRouter(RouterDeps{
		Logger:         log,
		Proxy:          proxyClient,
		RabbitMQStatus: func() string { return "connected" },
	})
}

func TestCatalogMoviesListRoute(t *testing.T) {
	var hits atomic.Int32
	var gotPath string
	var gotQuery url.Values

	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		gotPath = r.URL.Path
		gotQuery = r.URL.Query()

		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"items":[{"id":"64f000000000000000000001","title":"Blade Runner"}],"page":2,"limit":48,"total":1,"totalPages":1,"hasNextPage":false,"hasPrevPage":true}`))
	}))
	defer upstream.Close()

	router := newCatalogTestRouter(t, upstream.URL)

	t.Run("reenvía query params del contrato", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/movies?page=2&limit=48&q=blade&genre=Drama&genre=Sci-Fi&ignored=1", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200 (body: %s)", rec.Code, rec.Body.String())
		}
		if gotPath != "/internal/movies" {
			t.Errorf("upstream path = %q, esperaba /internal/movies", gotPath)
		}
		if gotQuery.Get("page") != "2" || gotQuery.Get("limit") != "48" || gotQuery.Get("q") != "blade" {
			t.Errorf("query inesperada: %v", gotQuery)
		}
		if genres := gotQuery["genre"]; len(genres) != 2 || genres[0] != "Drama" || genres[1] != "Sci-Fi" {
			t.Errorf("genres = %v, esperaba [Drama Sci-Fi]", genres)
		}
		if gotQuery.Has("ignored") {
			t.Errorf("no debería reenviar parámetros fuera de contrato: %v", gotQuery)
		}
	})

	t.Run("rechaza page o limit inválidos en el borde sin invocar upstream", func(t *testing.T) {
		before := hits.Load()
		for _, target := range []string{"/api/movies?page=0", "/api/movies?limit=101", "/api/movies?page=abc"} {
			req := httptest.NewRequest(http.MethodGet, target, nil)
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != http.StatusBadRequest {
				t.Errorf("%s: status = %d, esperaba 400", target, rec.Code)
			}
			var errResp ErrorResponse
			if err := json.Unmarshal(rec.Body.Bytes(), &errResp); err != nil {
				t.Fatalf("%s: JSON inválido: %v", target, err)
			}
			if errResp.Error.Code != CodeBadUserInput {
				t.Errorf("%s: code = %q, esperaba %q", target, errResp.Error.Code, CodeBadUserInput)
			}
		}
		if hits.Load() != before {
			t.Errorf("se invocó al upstream %d veces ante entradas inválidas", hits.Load()-before)
		}
	})
}

func TestCatalogMovieDetailAndReviewsRoutes(t *testing.T) {
	var hits atomic.Int32
	const validID = "64f000000000000000000001"
	const missingID = "64f000000000000000000099"

	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		w.Header().Set("Content-Type", "application/json")

		switch r.URL.Path {
		case "/internal/movies/" + validID:
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write([]byte(`{"id":"` + validID + `","title":"Blade Runner"}`))
		case "/internal/movies/" + validID + "/reviews":
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write([]byte(`{"items":[],"page":1,"limit":5,"total":0,"totalPages":0,"hasNextPage":false,"hasPrevPage":false}`))
		default:
			w.WriteHeader(http.StatusNotFound)
			_, _ = w.Write([]byte(`{"error":{"code":"MOVIE_NOT_FOUND","message":"La película solicitada no existe."}}`))
		}
	}))
	defer upstream.Close()

	router := newCatalogTestRouter(t, upstream.URL)

	t.Run("detalle válido devuelve 200", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/movies/"+validID, nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
	})

	t.Run("película inexistente propaga 404 MOVIE_NOT_FOUND", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/movies/"+missingID, nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusNotFound {
			t.Fatalf("status = %d, esperaba 404", rec.Code)
		}
		var errResp ErrorResponse
		if err := json.Unmarshal(rec.Body.Bytes(), &errResp); err != nil {
			t.Fatalf("JSON 404 inválido: %v", err)
		}
		if errResp.Error.Code != "MOVIE_NOT_FOUND" {
			t.Errorf("code = %q, esperaba MOVIE_NOT_FOUND", errResp.Error.Code)
		}
	})

	t.Run("reseñas válidas con paginación devuelven 200", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/movies/"+validID+"/reviews?page=1&limit=5", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
	})

	t.Run("ID malformado o paginación inválida se rechazan en el borde sin llamar upstream", func(t *testing.T) {
		before := hits.Load()
		invalidURLs := []string{
			"/api/movies/blade-runner",
			"/api/movies/not-an-objectid/reviews",
			"/api/movies/" + validID + "/reviews?limit=0",
			"/api/movies/" + validID + "/reviews?page=-1",
		}
		for _, target := range invalidURLs {
			req := httptest.NewRequest(http.MethodGet, target, nil)
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)

			if rec.Code != http.StatusBadRequest {
				t.Errorf("%s: status = %d, esperaba 400", target, rec.Code)
			}
		}
		if hits.Load() != before {
			t.Errorf("upstream recibió %d llamadas ante errores de borde", hits.Load()-before)
		}
	})
}

func TestCatalogUsersRouteAndUpstreamDown(t *testing.T) {
	var hits atomic.Int32
	var gotPath string
	var gotQuery url.Values

	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		gotPath = r.URL.Path
		gotQuery = r.URL.Query()
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"items":[{"id":"usr_0001","displayName":"Alice"}],"total":1}`))
	}))

	router := newCatalogTestRouter(t, upstream.URL)

	t.Run("GET /api/users reenvía q y limit", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/users?q=usr_000&limit=50", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
		if gotPath != "/internal/users" || gotQuery.Get("q") != "usr_000" || gotQuery.Get("limit") != "50" {
			t.Errorf("upstream recibió path=%q query=%v", gotPath, gotQuery)
		}
	})

	t.Run("GET /api/users con limit inválido responde 400 sin llamar upstream", func(t *testing.T) {
		before := hits.Load()
		req := httptest.NewRequest(http.MethodGet, "/api/users?limit=200", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusBadRequest {
			t.Fatalf("status = %d, esperaba 400", rec.Code)
		}
		if hits.Load() != before {
			t.Errorf("no debía llamar al upstream con limit=200")
		}
	})

	t.Run("GET /api/users/{userId}/reviews reenvía minRating y limit", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/users/usr_0007/reviews?minRating=4&limit=3&ignored=1", nil)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)

		if rec.Code != http.StatusOK {
			t.Fatalf("status = %d, esperaba 200", rec.Code)
		}
		if gotPath != "/internal/users/usr_0007/reviews" ||
			gotQuery.Get("minRating") != "4" || gotQuery.Get("limit") != "3" || gotQuery.Has("ignored") {
			t.Errorf("upstream recibió path=%q query=%v", gotPath, gotQuery)
		}
	})

	t.Run("GET /api/users/{userId}/reviews inválido responde 400 sin llamar upstream", func(t *testing.T) {
		before := hits.Load()
		for _, target := range []string{
			"/api/users/usr_0000/reviews",
			"/api/users/usr_2001/reviews",
			"/api/users/admin/reviews",
			"/api/users/usr_0001/reviews?minRating=0",
			"/api/users/usr_0001/reviews?minRating=6",
			"/api/users/usr_0001/reviews?minRating=x",
			"/api/users/usr_0001/reviews?limit=0",
			"/api/users/usr_0001/reviews?limit=101",
		} {
			req := httptest.NewRequest(http.MethodGet, target, nil)
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)
			if rec.Code != http.StatusBadRequest {
				t.Errorf("%s: status = %d, esperaba 400", target, rec.Code)
			}
		}
		if hits.Load() != before {
			t.Errorf("upstream recibió %d llamadas ante parámetros inválidos", hits.Load()-before)
		}
	})

	upstream.Close()

	t.Run("catalog-service caído responde 503 UPSTREAM_UNAVAILABLE", func(t *testing.T) {
		req := httptest.NewRequest(http.MethodGet, "/api/movies", nil)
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
