package engine

import (
	"bufio"
	"bytes"
	"context"
	"io"
	"os"
	"os/exec"
	"runtime"
	"strings"
	"testing"
	"time"
)

type writer struct{ bytes.Buffer }

func (*writer) Close() error { return nil }

func fake(frames string) (*Client, *writer) {
	input := &writer{}
	scanner := bufio.NewScanner(strings.NewReader(frames))
	scanner.Buffer(make([]byte, 1024), MaxFrame)
	return &Client{input: input, output: scanner}, input
}

func TestResponseMustMatchRequest(t *testing.T) {
	client, _ := fake("{\"id\":2,\"kind\":\"result\",\"result\":{}}\n")
	if _, err := client.Call("hello", nil, nil); err == nil {
		t.Fatal("accepted wrong response ID")
	}
	if _, err := client.Call("hello", nil, nil); err == nil {
		t.Fatal("reused broken channel")
	}
}
func TestLogAndResult(t *testing.T) {
	client, input := fake("{\"id\":1,\"kind\":\"log\",\"message\":\"hello\"}\n{\"id\":1,\"kind\":\"result\",\"result\":{\"ok\":true}}\n")
	var logs []string
	result, err := client.Call("hello", map[string]any{}, func(s string) { logs = append(logs, s) })
	if err != nil || string(result) != "{\"ok\":true}" || len(logs) != 1 {
		t.Fatalf("%s %v %v", result, err, logs)
	}
	if !strings.Contains(input.String(), "\"id\":1") {
		t.Fatal("request ID missing")
	}
}
func TestErrorDoesNotPoisonProtocol(t *testing.T) {
	client, _ := fake("{\"id\":1,\"kind\":\"error\",\"message\":\"no\"}\n{\"id\":2,\"kind\":\"result\",\"result\":{}}\n")
	if _, err := client.Call("inspect", nil, nil); err == nil {
		t.Fatal("ignored error")
	}
	if _, err := client.Call("hello", nil, nil); err != nil {
		t.Fatal(err)
	}
}
func TestRequestLimitBeforeWrite(t *testing.T) {
	client, input := fake("")
	if _, err := client.Call("prepare", strings.Repeat("x", 65536), nil); err == nil {
		t.Fatal("oversized request allowed")
	}
	if input.Len() != 0 {
		t.Fatal("oversized request was written")
	}
}
func TestMalformedFrameAndEOF(t *testing.T) {
	for _, frame := range []string{"", "not json\n", "{\"id\":1,\"kind\":\"unknown\"}\n"} {
		client, _ := fake(frame)
		if _, err := client.Call("hello", nil, nil); err == nil {
			t.Fatalf("accepted %q", frame)
		}
	}
}

var _ io.WriteCloser = (*writer)(nil)

func TestCloseDrainsRejectedResponse(t *testing.T) {
	if os.Getenv("ALTIVEIL_TEST_PIPE_CHILD") == "1" {
		_, _ = os.Stdout.WriteString("{\"id\":99,\"kind\":\"result\"}\n")
		_, _ = os.Stdout.WriteString(strings.Repeat("x", 2*1024*1024))
		return
	}
	cmd := exec.Command(os.Args[0], "-test.run=^TestCloseDrainsRejectedResponse$")
	cmd.Env = append(os.Environ(), "ALTIVEIL_TEST_PIPE_CHILD=1")
	input, err := cmd.StdinPipe()
	if err != nil {
		t.Fatal(err)
	}
	output, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err = cmd.Start(); err != nil {
		t.Fatal(err)
	}
	defer func() { _ = cmd.Process.Kill() }()
	client := &Client{cmd: cmd, input: input, output: bufio.NewScanner(output), rawOutput: output, directory: t.TempDir()}
	if _, err = client.Call("hello", nil, nil); err == nil {
		t.Fatal("accepted wrong request ID")
	}
	done := make(chan error, 1)
	go func() { done <- client.Close() }()
	select {
	case err = <-done:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(10 * time.Second):
		t.Fatal("Close deadlocked on unread output")
	}
}

func TestHelperSleepWorkerProcess(t *testing.T) {
	if os.Getenv("GO_TEST_SLEEP_WORKER") != "1" {
		return
	}
	mode := os.Getenv("GO_TEST_WORKER_MODE")
	if mode == "abort" {
		time.Sleep(10 * time.Second)
		return
	}
	scanner := bufio.NewScanner(os.Stdin)
	if scanner.Scan() {
		time.Sleep(150 * time.Millisecond)
		_, _ = os.Stdout.WriteString("{\"id\":1,\"kind\":\"result\",\"result\":{\"ok\":true}}\n")
	}
}

func startSleepHelper(t *testing.T, mode string) *Client {
	t.Helper()
	cmd := exec.Command(os.Args[0], "-test.run=^TestHelperSleepWorkerProcess$")
	cmd.Env = append(os.Environ(), "GO_TEST_SLEEP_WORKER=1", "GO_TEST_WORKER_MODE="+mode)
	input, err := cmd.StdinPipe()
	if err != nil {
		t.Fatal(err)
	}
	output, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err = cmd.Start(); err != nil {
		t.Fatal(err)
	}
	scanner := bufio.NewScanner(output)
	scanner.Buffer(make([]byte, 64*1024), MaxFrame)
	return &Client{
		cmd:       cmd,
		tree:      attachProcessTree(cmd),
		input:     input,
		output:    scanner,
		rawOutput: output,
		directory: t.TempDir(),
		done:      make(chan struct{}),
	}
}

func TestCallContextTimeoutAndNonAbortableProtection(t *testing.T) {
	beforeGoroutines := runtime.NumGoroutine()
	c := startSleepHelper(t, "abort")
	ctx, cancel := context.WithTimeout(context.Background(), 120*time.Millisecond)
	defer cancel()
	_, err := c.CallContext(ctx, "prepare", map[string]any{}, true, nil)
	if err == nil || !strings.Contains(err.Error(), "タイムアウト") {
		t.Fatalf("expected timeout error, got: %v", err)
	}
	if _, statErr := os.Stat(c.directory); !os.IsNotExist(statErr) {
		t.Fatalf("expected staging directory %s to be cleaned up", c.directory)
	}
	if _, nextErr := c.Call("hello", map[string]any{}, nil); nextErr == nil {
		t.Fatal("expected subsequent call on dead client to fail")
	}

	protected := startSleepHelper(t, "complete")
	pCtx, pCancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer pCancel()
	raw, pErr := protected.CallContext(pCtx, "install", map[string]any{}, false, nil)
	if pErr != nil || !strings.Contains(string(raw), `"ok":true`) {
		_ = protected.Close()
		t.Fatalf("expected allowAbort=false to complete without abort, got raw=%s err=%v", raw, pErr)
	}
	_ = protected.Close()
	time.Sleep(100 * time.Millisecond)
	if runtime.NumGoroutine() > beforeGoroutines {
		t.Fatalf("goroutine leak suspected: before=%d after=%d", beforeGoroutines, runtime.NumGoroutine())
	}
}
