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
)

const (
	graphQLPath      = "/internal/graphql"
	maxResponseBytes = 1 << 20
)

const persistInteractionMutation = `mutation PersistInteraction($input: UpsertReviewInput!) {
  upsertReview(input: $input) {
    id
    movieId
    userId
    rating
    comment
  }
}`

var (
	// ErrTransient marks a failure that may succeed if retried later.
	ErrTransient = errors.New("transient repository error")
	// ErrPermanent marks a failure that will not succeed on retry.
	ErrPermanent = errors.New("permanent repository error")
)

var permanentGraphQLCodes = map[string]struct{}{
	"BAD_USER_INPUT": {},
	"NOT_FOUND":      {},
}

// Review is the persisted review returned by Repository.
type Review struct {
	ID      string `json:"id"`
	MovieID string `json:"movieId"`
	UserID  string `json:"userId"`
	Rating  int    `json:"rating"`
	Comment string `json:"comment"`
}

// UpsertReviewInput is the UpsertReviewInput GraphQL input.
type UpsertReviewInput struct {
	MovieID string `json:"movieId"`
	UserID  string `json:"userId"`
	Rating  int    `json:"rating"`
	Comment string `json:"comment"`
}

// Client calls the Repository GraphQL endpoint using net/http.
type Client struct {
	endpoint string
	http     *http.Client
}

// New builds a Repository client for the given base URL.
func New(baseURL string, timeout time.Duration) *Client {
	return &Client{
		endpoint: strings.TrimRight(baseURL, "/") + graphQLPath,
		http: &http.Client{
			Timeout: timeout,
		},
	}
}

// UpsertReview persists a review idempotently by (user_id, movie_id).
func (c *Client) UpsertReview(ctx context.Context, input UpsertReviewInput) (Review, error) {
	body, err := json.Marshal(graphQLRequest{
		Query:     persistInteractionMutation,
		Variables: upsertReviewVariables{Input: input},
	})
	if err != nil {
		return Review{}, fmt.Errorf("%w: marshal request: %v", ErrPermanent, err)
	}

	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.endpoint, bytes.NewReader(body))
	if err != nil {
		return Review{}, fmt.Errorf("%w: build request: %v", ErrPermanent, err)
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "application/json")

	resp, err := c.http.Do(req)
	if err != nil {
		return Review{}, fmt.Errorf("%w: request failed: %v", ErrTransient, err)
	}
	defer resp.Body.Close()

	payload, err := io.ReadAll(io.LimitReader(resp.Body, maxResponseBytes))
	if err != nil {
		return Review{}, fmt.Errorf("%w: read response: %v", ErrTransient, err)
	}

	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return Review{}, classifyStatus(resp.StatusCode, strings.TrimSpace(string(payload)))
	}

	var decoded graphQLResponse
	if err := json.Unmarshal(payload, &decoded); err != nil {
		return Review{}, fmt.Errorf("%w: decode response: %v", ErrTransient, err)
	}

	if len(decoded.Errors) > 0 {
		return Review{}, graphQLError(decoded.Errors)
	}
	if decoded.Data.UpsertReview == nil {
		return Review{}, fmt.Errorf("%w: response has no upsertReview data", ErrTransient)
	}

	return *decoded.Data.UpsertReview, nil
}

// IsPermanent reports whether err is a non-retryable Repository failure.
func IsPermanent(err error) bool {
	return errors.Is(err, ErrPermanent)
}

func classifyStatus(status int, body string) error {
	switch {
	case status == http.StatusRequestTimeout, status == http.StatusTooManyRequests, status == http.StatusTooEarly:
		return fmt.Errorf("%w: HTTP %d: %s", ErrTransient, status, body)
	case status >= 500:
		return fmt.Errorf("%w: HTTP %d: %s", ErrTransient, status, body)
	case status >= 400:
		return fmt.Errorf("%w: HTTP %d: %s", ErrPermanent, status, body)
	default:
		return fmt.Errorf("%w: unexpected HTTP %d: %s", ErrTransient, status, body)
	}
}

func graphQLError(entries []graphQLErrorEntry) error {
	messages := make([]string, 0, len(entries))
	permanent := true
	for _, entry := range entries {
		messages = append(messages, entry.Message)
		if _, ok := permanentGraphQLCodes[entry.Extensions.Code]; !ok {
			permanent = false
		}
	}

	message := strings.Join(messages, "; ")
	if permanent {
		return fmt.Errorf("%w: %s", ErrPermanent, message)
	}
	return fmt.Errorf("%w: %s", ErrTransient, message)
}

type graphQLRequest struct {
	Query     string `json:"query"`
	Variables any    `json:"variables,omitempty"`
}

type upsertReviewVariables struct {
	Input UpsertReviewInput `json:"input"`
}

type graphQLResponse struct {
	Data struct {
		UpsertReview *Review `json:"upsertReview"`
	} `json:"data"`
	Errors []graphQLErrorEntry `json:"errors"`
}

type graphQLErrorEntry struct {
	Message    string `json:"message"`
	Extensions struct {
		Code string `json:"code"`
	} `json:"extensions"`
}
