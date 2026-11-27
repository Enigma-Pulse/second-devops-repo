# Download dependencies before sources to reuse the cache.
FROM golang:1.26-alpine AS builder
WORKDIR /build
COPY backend/go.mod backend/go.sum ./
RUN go mod download && go mod verify
COPY backend/ ./
RUN CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /out/app .
# Keep the compiler and shell out of the runtime image.
FROM scratch
WORKDIR /app
COPY --from=builder /out/app /app/app
COPY frontend/ /app/static/
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/app/app"]
