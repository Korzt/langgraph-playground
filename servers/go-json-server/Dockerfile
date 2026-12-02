# Product catalog server: static binary on distroless, non-root.
FROM golang:1.24-alpine AS build
WORKDIR /src
COPY go.mod ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/server .

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/server /server
COPY data/products.json /data/products.json
ENV DATA_PATH=/data/products.json PORT=3000
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=5s --retries=3 CMD ["/server", "-healthcheck"]
ENTRYPOINT ["/server"]
