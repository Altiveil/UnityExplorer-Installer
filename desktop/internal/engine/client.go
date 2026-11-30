// Package engine owns the only worker process and serialises all state changes.
package engine

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"time"
)

const MaxFrame = 32 * 1024 * 1024

type Frame struct {
	ID      uint64          `json:"id"`
	Kind    string          `json:"kind"`
	Message string          `json:"message"`
	Result  json.RawMessage `json:"result"`
}

type scanLine struct {
	ok   bool
	data []byte
	err  error
}

type Client struct {
	mu         sync.Mutex
	cmd        *exec.Cmd
	tree       *processTree
	input      io.WriteCloser
	output     *bufio.Scanner
	rawOutput  io.ReadCloser
	directory  string
	next       uint64
	dead       bool
	readerOnce sync.Once
	doneOnce   sync.Once
	done       chan struct{}
	lines      chan scanLine
}

func (c *Client) closeDone() {
	c.doneOnce.Do(func() {
		if c.done == nil {
			c.done = make(chan struct{})
		}
		close(c.done)
	})
}

func (c *Client) ensureReader() <-chan scanLine {
	c.readerOnce.Do(func() {
		if c.done == nil {
			c.done = make(chan struct{})
		}
		lines := make(chan scanLine)
		c.lines = lines
		go func() {
			defer close(lines)
			for c.output.Scan() {
				raw := append([]byte(nil), c.output.Bytes()...)
				select {
				case lines <- scanLine{ok: true, data: raw}:
				case <-c.done:
					return
				}
			}
			select {
			case lines <- scanLine{ok: false, err: c.output.Err()}:
			case <-c.done:
			}
		}()
	})
	return c.lines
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
	tree := attachProcessTree(cmd)
	scanner := bufio.NewScanner(output)
	scanner.Buffer(make([]byte, 64*1024), MaxFrame)
	return &Client{cmd: cmd, tree: tree, input: input, output: scanner, rawOutput: output, directory: directory, done: make(chan struct{})}, nil
}

func (c *Client) IsDead() bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.dead
}

func (c *Client) Call(method string, args any, log func(string)) (json.RawMessage, error) {
	return c.CallContext(context.Background(), method, args, false, log)
}

func (c *Client) CallContext(ctx context.Context, method string, args any, allowAbort bool, log func(string)) (json.RawMessage, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.dead {
		return nil, errors.New("導入エンジンが停止しています。アプリを再起動してください。")
	}
	if err := ctx.Err(); err != nil {
		return nil, err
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

	lines := c.ensureReader()
	for {
		var cancelCh <-chan struct{}
		if allowAbort {
			cancelCh = ctx.Done()
		}
		select {
		case <-cancelCh:
			c.dead = true
			c.closeDone()
			if c.input != nil {
				_ = c.input.Close()
			}
			if c.tree != nil {
				_ = c.tree.Terminate()
				_ = c.tree.Close()
				c.tree = nil
			}
			if c.cmd != nil && c.cmd.Process != nil {
				_ = c.cmd.Process.Kill()
			}
			if c.cmd != nil {
				cmd := c.cmd
				c.cmd = nil
				waitDone := make(chan struct{})
				go func() {
					defer close(waitDone)
					for range lines {
					}
					if c.rawOutput != nil {
						_ = c.rawOutput.Close()
					}
					_ = cmd.Wait()
				}()
				select {
				case <-waitDone:
				case <-time.After(5 * time.Second):
				}
			}
			if c.directory != "" {
				for attempt := 0; attempt < 5; attempt++ {
					if err := os.RemoveAll(c.directory); err == nil || os.IsNotExist(err) {
						break
					}
					time.Sleep(100 * time.Millisecond)
				}
			}
			return nil, errors.New("処理がタイムアウトまたは中断されました。")
		case ev, open := <-lines:
			if !open || !ev.ok {
				c.dead = true
				return nil, fmt.Errorf("導入エンジンとの接続が終了しました: %v", ev.err)
			}
			var frame Frame
			if err = json.Unmarshal(ev.data, &frame); err != nil || frame.ID != c.next {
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
	}
}

// Close waits for the in-flight operation, then EOF performs stage cleanup.
// Never kill a worker midway through a filesystem transaction.
func (c *Client) Close() error {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.dead = true
	c.closeDone()
	if c.cmd == nil {
		return nil
	}
	c.input.Close()
	if c.lines != nil {
		for range c.lines {
		}
	}
	if c.rawOutput != nil {
		_, _ = io.Copy(io.Discard, c.rawOutput)
		_ = c.rawOutput.Close()
	}
	err := c.cmd.Wait()
	c.cmd = nil
	if c.tree != nil {
		_ = c.tree.Close()
		c.tree = nil
	}
	cleanup := os.RemoveAll(c.directory)
	return errors.Join(err, cleanup)
}
