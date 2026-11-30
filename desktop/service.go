package main

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"sync/atomic"
	"time"

	"altiveil.dev/unityexplorer-installer/internal/engine"
	"github.com/wailsapp/wails/v3/pkg/application"
)

type Service struct {
	app         *application.App
	window      *application.WebviewWindow
	client      *engine.Client
	startClient func() (*engine.Client, error)
	busy        atomic.Bool
}

// Execute is the explicit operation allowlist. A CAS rejects overlapping calls
// instead of queuing stale installation intent behind a preview refresh.
func (s *Service) Execute(method string, args map[string]any) (json.RawMessage, error) {
	var timeout time.Duration
	var allowAbort bool
	switch method {
	case "hello", "inspect", "diagnose", "history", "discard":
		timeout = 90 * time.Second
		allowAbort = true
	case "prepare":
		timeout = 360 * time.Second
		allowAbort = true
	case "install", "rollback":
		timeout = 0
		allowAbort = false
	default:
		return nil, errors.New("未対応の操作です。")
	}
	if !s.busy.CompareAndSwap(false, true) {
		return nil, errors.New("処理中です。完了を待ってください。")
	}
	defer s.busy.Store(false)
	if s.client != nil && s.client.IsDead() {
		if method == "install" {
			return nil, errors.New("導入エンジンが再起動されました。プレビューをやり直してください。")
		}
		if err := s.restartClient(); err != nil {
			return nil, err
		}
	}
	ctx := context.Background()
	if timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, timeout)
		defer cancel()
	}
	return s.client.CallContext(ctx, method, args, allowAbort, func(message string) { s.app.Event.Emit("engine-log", message) })
}

func (s *Service) Close() error {
	if s.client != nil {
		return s.client.Close()
	}
	return nil
}

func (s *Service) restartClient() error {
	if s.client != nil {
		_ = s.client.Close()
	}
	if s.startClient == nil {
		return errors.New("導入エンジンが停止しています。アプリを再起動してください。")
	}
	client, err := s.startClient()
	if err != nil {
		return err
	}
	hello, err := client.Call("hello", map[string]any{}, nil)
	if err != nil {
		_ = client.Close()
		return err
	}
	var handshake struct {
		Protocol int `json:"protocol"`
	}
	if err = json.Unmarshal(hello, &handshake); err != nil || handshake.Protocol != 1 {
		_ = client.Close()
		return errors.New("互換性のないエンジンプロトコルです。")
	}
	s.client = client
	return nil
}

func (s *Service) Select(kind string) (string, error) {
	switch kind {
	case "folder", "exe", "zip", "json":
	default:
		return "", errors.New("未対応のファイル形式です。")
	}
	if !s.busy.CompareAndSwap(false, true) {
		return "", errors.New("処理中です。")
	}
	defer s.busy.Store(false)
	dialog := s.app.Dialog.OpenFile().AttachToWindow(s.window)
	switch kind {
	case "folder":
		dialog.CanChooseDirectories(true).CanChooseFiles(false)
	case "exe":
		dialog.CanChooseFiles(true).AddFilter("Unity game", "*.exe")
	case "zip":
		dialog.CanChooseFiles(true).AddFilter("Package", "*.zip")
	case "json":
		dialog.CanChooseFiles(true).AddFilter("Catalog", "*.json")
	}
	return dialog.PromptForSingleSelection()
}

func (s *Service) SaveReport(content string) (bool, error) {
	if len(content) > 16*1024*1024 {
		return false, errors.New("レポートが大きすぎます。")
	}
	if !s.busy.CompareAndSwap(false, true) {
		return false, errors.New("処理中です。")
	}
	defer s.busy.Store(false)
	path, err := s.app.Dialog.SaveFile().SetFilename("altiveil-report.txt").AttachToWindow(s.window).PromptForSingleSelection()
	if err != nil || path == "" {
		return false, err
	}
	err = os.WriteFile(path, []byte(content), 0600)
	return err == nil, err
}
