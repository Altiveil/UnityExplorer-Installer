// Package engine owns the only worker process and serialises all state changes.
package engine

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
)

const MaxFrame = 32 * 1024 * 1024

type Frame struct {
	ID      uint64          `json:"id"`
	Kind    string          `json:"kind"`
	Message string          `json:"message"`
	Result  json.RawMessage `json:"result"`
}

type Client struct {
	mu        sync.Mutex
	cmd       *exec.Cmd
	input     io.WriteCloser
	output    *bufio.Scanner
	rawOutput io.ReadCloser
	directory string
	next      uint64
	dead      bool
}

// Start extracts to a fresh user-temporary directory, never a searched PATH.
func Start(payload []byte) (*Client, error) {
	if len(payload) < 2 || !bytes.Equal(payload[:2], []byte("MZ")) {
		return nil, errors.New("invalid embedded engine")
	}
	directory, err := os.MkdirTemp("", "altiveil-engine-")
	if err != nil {
		return nil, err
	}
	path := filepath.Join(directory, "engine.exe")
	if err = os.WriteFile(path, payload, 0600); err != nil {
		os.RemoveAll(directory)
		return nil, err
	}
	cmd := exec.Command(path)
	hideWindow(cmd)
	cmd.Dir = directory
	cmd.Env = append(os.Environ(), "PYTHONUTF8=1", "PYINSTALLER_RESET_ENVIRONMENT=1")
	input, err := cmd.StdinPipe()
	if err != nil {
		os.RemoveAll(directory)
		return nil, err
	}
	output, err := cmd.StdoutPipe()
	if err != nil {
		input.Close()
		os.RemoveAll(directory)
		return nil, err
	}
	// No console windows and no unbounded buffered stderr. Protocol errors carry
	// actionable messages. Startup errors are reported through EOF/exit status.
	cmd.Stderr = io.Discard
	if err = cmd.Start(); err != nil {
		input.Close()
		output.Close()
		os.RemoveAll(directory)
		return nil, err
	}
	scanner := bufio.NewScanner(output)
	scanner.Buffer(make([]byte, 64*1024), MaxFrame)
	return &Client{cmd: cmd, input: input, output: scanner, rawOutput: output, directory: directory}, nil
}

func (c *Client) Call(method string, args any, log func(string)) (json.RawMessage, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.dead {
		return nil, errors.New("導入エンジンが停止しています。アプリを再起動してください。")
	}
	c.next++
	request, err := json.Marshal(map[string]any{"id": c.next, "method": method, "args": args})
	if err != nil {
		return nil, err
	}
	if len(request)+1 > 64*1024 {
		return nil, errors.New("要求が大きすぎます。")
	}
	if _, err = c.input.Write(append(request, '\n')); err != nil {
		c.dead = true
		return nil, err
	}
	for c.output.Scan() {
		var frame Frame
		if err = json.Unmarshal(c.output.Bytes(), &frame); err != nil || frame.ID != c.next {
			c.dead = true
			return nil, errors.New("導入エンジンの応答が不正です。")
		}
		switch frame.Kind {
		case "log":
			if log != nil {
				log(frame.Message)
			}
		case "result":
			return frame.Result, nil
		case "error":
			return nil, errors.New(frame.Message)
		default:
			c.dead = true
			return nil, errors.New("未知のエンジン応答です。")
		}
	}
	c.dead = true
	return nil, fmt.Errorf("導入エンジンとの接続が終了しました: %v", c.output.Err())
}

// Close waits for the in-flight operation, then EOF performs stage cleanup.
// Never kill a worker midway through a filesystem transaction.
func (c *Client) Close() error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.cmd == nil {
		return nil
	}
	c.dead = true
	c.input.Close()
	// A rejected/malformed frame may leave unread output. Drain it so the child
	// cannot block on a full pipe while Wait waits for the child to exit.
	if c.rawOutput != nil {
		_, _ = io.Copy(io.Discard, c.rawOutput)
		_ = c.rawOutput.Close()
	}
	err := c.cmd.Wait()
	c.cmd = nil
	cleanup := os.RemoveAll(c.directory)
	return errors.Join(err, cleanup)
}
