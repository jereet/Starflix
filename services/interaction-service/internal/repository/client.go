// Package repository implementa el cliente GraphQL (net/http) hacia Repository.
package repository

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	"github.com/jereet/Starflix/services/interaction-service/internal/interaction"
)

const (
	graphQLPath      = "/internal/graphql"
	maxResponseBytes = 1 << 20
)

const referencesQuery = `query InteractionReferences($userId: ID!, $movieId: ID!) {
  user(id: $userId) { id }
  movie(id: $movieId) { id }
}`

const reviewQuery = `query InteractionReview($userId: ID!, $movieId: ID!) {
  review(userId: $userId, movieId: $movieId) {
    id
    movieId
    userId
    userName
    rating
    comment
    date
    source
  }
}`

const systemStateQuery = `query InteractionSystemState {
  systemState { curation { status } }
}`

// ErrUnavailable indica que Repository no respondió de forma utilizable
// (red, timeout, HTTP no 2xx, JSON inválido o errores GraphQL).
var ErrUnavailable = errors.New("repository unavailable")

// Client consulta el endpoint GraphQL de Repository.
type Client struct {
	endpoint string
	http     *http.Client
}

var (
	_ interaction.ReferenceChecker = (*Client)(nil)
	_ interaction.ReviewFinder     = (*Client)(nil)
)

// New construye un cliente para la URL base de Repository (p. ej. http://repository:8000).
func New(baseURL string, timeout time.Duration) *Client {
	return &Client{
		endpoint: strings.TrimRight(baseURL, "/") + graphQLPath,
		http:     &http.Client{Timeout: timeout},
	}
}

type idOnly struct {
	ID string `json:"id"`
}

// CheckReferences verifica en una sola petición que existan el usuario y la película.
// `movie(id)` solo lee la colección `movies`: una película en cuarentena
// (duplicada) no existe para este servicio.
func (c *Client) CheckReferences(ctx context.Context, userID, movieID string) (interaction.References, error) {
	var data struct {
		User  *idOnly `json:"user"`
		Movie *idOnly `json:"movie"`
	}
	if err := c.query(ctx, referencesQuery, map[string]string{"userId": userID, "movieId": movieID}, &data); err != nil {
		return interaction.References{}, err
	}
	return interaction.References{
		UserExists:  data.User != nil,
		MovieExists: data.Movie != nil,
	}, nil
}

type reviewDTO struct {
	ID       string  `json:"id"`
	MovieID  string  `json:"movieId"`
	UserID   string  `json:"userId"`
	UserName *string `json:"userName"`
	Rating   *int    `json:"rating"`
	Comment  string  `json:"comment"`
	Date     *string `json:"date"`
	Source   *string `json:"source"`
}

// FindReview devuelve la reseña vigente del usuario sobre la película o nil si no existe.
func (c *Client) FindReview(ctx context.Context, userID, movieID string) (*interaction.Review, error) {
	var data struct {
		Review *reviewDTO `json:"review"`
	}
	if err := c.query(ctx, reviewQuery, map[string]string{"userId": userID, "movieId": movieID}, &data); err != nil {
		return nil, err
	}
	if data.Review == nil {
		return nil, nil
	}
	review := interaction.Review(*data.Review)
	return &review, nil
}

// CurationStatus devuelve systemState.curation.status (pending, running, done o degraded).
func (c *Client) CurationStatus(ctx context.Context) (string, error) {
	var data struct {
		SystemState *struct {
			Curation *struct {
				Status string `json:"status"`
			} `json:"curation"`
		} `json:"systemState"`
	}
	if err := c.query(ctx, systemStateQuery, nil, &data); err != nil {
		return "", err
	}
	if data.SystemState == nil || data.SystemState.Curation == nil || data.SystemState.Curation.Status == "" {
		return "", fmt.Errorf("%w: response has no systemState.curation.status", ErrUnavailable)
	}
	return data.SystemState.Curation.Status, nil
}

type graphQLRequest struct {
	Query     string `json:"query"`
	Variables any    `json:"variables,omitempty"`
}

type graphQLResponse struct {
	Data   json.RawMessage `json:"data"`
	Errors []struct {
		Message    string `json:"message"`
		Extensions struct {
			Code string `json:"code"`
		} `json:"extensions"`
	} `json:"errors"`
}

func (c *Client) query(ctx context.Context, query string, variables any, out any) error {
	body, err := json.Marshal(graphQLRequest{Query: query, Variables: variables})
	if err != nil {
		return fmt.Errorf("%w: marshal request: %v", ErrUnavailable, err)
	}

	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.endpoint, bytes.NewReader(body))
	if err != nil {
		return fmt.Errorf("%w: build request: %v", ErrUnavailable, err)
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "application/json")

	resp, err := c.http.Do(req)
	if err != nil {
		return fmt.Errorf("%w: request failed: %v", ErrUnavailable, err)
	}
	defer resp.Body.Close()

	payload, err := io.ReadAll(io.LimitReader(resp.Body, maxResponseBytes))
	if err != nil {
		return fmt.Errorf("%w: read response: %v", ErrUnavailable, err)
	}
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return fmt.Errorf("%w: HTTP %d: %s", ErrUnavailable, resp.StatusCode, strings.TrimSpace(string(payload)))
	}

	var decoded graphQLResponse
	if err := json.Unmarshal(payload, &decoded); err != nil {
		return fmt.Errorf("%w: decode response: %v", ErrUnavailable, err)
	}
	if len(decoded.Errors) > 0 {
		messages := make([]string, 0, len(decoded.Errors))
		for _, entry := range decoded.Errors {
			messages = append(messages, fmt.Sprintf("%s (%s)", entry.Message, entry.Extensions.Code))
		}
		return fmt.Errorf("%w: graphql: %s", ErrUnavailable, strings.Join(messages, "; "))
	}
	if len(decoded.Data) == 0 || string(decoded.Data) == "null" {
		return fmt.Errorf("%w: response has no data", ErrUnavailable)
	}
	if err := json.Unmarshal(decoded.Data, out); err != nil {
		return fmt.Errorf("%w: decode data: %v", ErrUnavailable, err)
	}
	return nil
}
