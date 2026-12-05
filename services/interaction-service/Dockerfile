# syntax=docker/dockerfile:1

FROM golang:1.23-alpine AS build

WORKDIR /src

COPY go.mod go.sum ./
RUN go mod download

COPY . .

RUN CGO_ENABLED=0 GOOS=linux go build \
    -trimpath \
    -ldflags="-s -w" \
    -o /out/interaction-service \
    ./cmd/interaction-service

FROM alpine:3.20

RUN addgroup -S app && adduser -S -G app app \
    && apk add --no-cache ca-certificates

COPY --from=build /out/interaction-service /usr/local/bin/interaction-service

USER app

EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/interaction-service"]
