# Stage 1: Build
FROM golang:1.26-alpine AS builder

WORKDIR /src

COPY go.mod go.sum ./
RUN go mod download

COPY cmd ./cmd
COPY internal ./internal

RUN CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /out/api-gateway ./cmd/gateway

# Stage 2: Runtime
FROM alpine:3.21

RUN apk add --no-cache ca-certificates musl-utils \
    && adduser -D -H -u 10001 appuser

COPY --from=builder /out/api-gateway /usr/local/bin/api-gateway

EXPOSE 8000

USER appuser

HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=5 \
    CMD wget -qO- http://127.0.0.1:8000/health >/dev/null || exit 1

ENTRYPOINT ["/usr/local/bin/api-gateway"]
