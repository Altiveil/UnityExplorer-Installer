package main

import (
	"encoding/json"
	"errors"
	"os"
	"sync/atomic"

	"altiveil.dev/unityexplorer-installer/internal/engine"
	"github.com/wailsapp/wails/v3/pkg/application"
)

type Service struct {
	app    *application.App
	window *application.WebviewWindow
	client *engine.Client
	busy   atomic.Bool
}

// Execute is the explicit operation allowlist. A CAS rejects overlapping calls
// instead of queuing stale installation intent behind a preview refresh.
func (s *Service) Execute(method string, args map[string]any) (json.RawMessage, error) {
	switch method {
	case "hello", "inspect", "prepare", "install", "discard", "diagnose", "rollback":
	default:
		return nil, errors.New("未対応の操作です。")
	}
	if !s.busy.CompareAndSwap(false, true) {
		return nil, errors.New("処理中です。完了を待ってください。")
	}
	defer s.busy.Store(false)
	return s.client.Call(method, args, func(message string) { s.app.Event.Emit("engine-log", message) })
}

func (s *Service) Select(kind string) (string, error) {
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
	default:
		return "", errors.New("未対応のファイル形式です。")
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
