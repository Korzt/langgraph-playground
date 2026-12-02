package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"time"

	"go-json-server/models"
	"go-json-server/utils"
)

var products []models.Product

func env(name, fallback string) string {
	if value := os.Getenv(name); value != "" {
		return value
	}
	return fallback
}

// healthcheck probes /health on this machine; the container's HEALTHCHECK runs it, since
// the distroless image has no shell or curl.
func healthcheck(port string) int {
	client := http.Client{Timeout: 3 * time.Second}
	resp, err := client.Get("http://127.0.0.1:" + port + "/health")
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return 1
	}
	return 0
}

func main() {
	check := flag.Bool("healthcheck", false, "probe /health and exit 0 if healthy")
	flag.Parse()

	port := env("PORT", "3000")
	if *check {
		os.Exit(healthcheck(port))
	}

	products = utils.LoadProducts(env("DATA_PATH", "data/products.json"))

	http.HandleFunc("/api/products", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(products)
	})
	http.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte("ok"))
	})

	log.Printf("Serving %d products on :%s", len(products), port)
	log.Fatal(http.ListenAndServe(":"+port, nil))
}
