package engine

import (
	"bufio"
	"strings"
	"testing"
)

func FuzzClientCallFrames(f *testing.F) {
	f.Add("{\"id\":1,\"kind\":\"result\",\"result\":{}}\n")
	f.Add("{\"id\":1,\"kind\":\"log\",\"message\":\"x\"}\n{\"id\":1,\"kind\":\"error\",\"message\":\"e\"}\n")
	f.Add("{\"id\":2,\"kind\":\"result\",\"result\":{}}\n")
	f.Add("not-json\n")
	f.Fuzz(func(t *testing.T, frames string) {
		input := &writer{}
		scanner := bufio.NewScanner(strings.NewReader(frames))
		scanner.Buffer(make([]byte, 1024), MaxFrame)
		client := &Client{input: input, output: scanner, done: make(chan struct{})}
		defer client.Close()
		_, _ = client.Call("hello", map[string]any{}, func(string) {})
	})
}
