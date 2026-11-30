package main

import (
	"embed"
	"encoding/json"
	"fmt"
	"io/fs"
	"os"

	"altiveil.dev/unityexplorer-installer/internal/engine"
	"github.com/wailsapp/wails/v3/pkg/application"
	"github.com/wailsapp/wails/v3/pkg/events"
)

//go:embed frontend/*
var assets embed.FS

//go:embed payload/engine.exe
var worker []byte

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		if len(os.Args) == 1 {
			showStartupError(err.Error())
		}
		os.Exit(1)
	}
}

func run() error {
	client, err := engine.Start(worker)
	if err != nil {
		return err
	}
	defer client.Close()
	hello, err := client.Call("hello", map[string]any{}, nil)
	if err != nil {
		return err
	}
	var handshake struct {
		Protocol int `json:"protocol"`
	}
	if err = json.Unmarshal(hello, &handshake); err != nil || handshake.Protocol != 1 {
		return fmt.Errorf("incompatible engine protocol")
	}
	if len(os.Args) == 3 && os.Args[1] == "--self-test" {
		return os.WriteFile(os.Args[2], hello, 0600)
	}
	frontend, err := fs.Sub(assets, "frontend")
	if err != nil {
		return err
	}
	service := &Service{
		client: client,
		startClient: func() (*engine.Client, error) {
			return engine.Start(worker)
		},
	}
	defer service.Close()
	app := application.New(application.Options{
		Name:        "Altiveil UnityExplorer Installer",
		Description: "UnityExplorer installation and recovery by Altiveil",
		Services:    []application.Service{application.NewService(service)},
		Assets:      application.AssetOptions{Handler: application.BundledAssetFileServer(frontend)},
		ShouldQuit:  func() bool { return !service.busy.Load() },
		OnShutdown:  func() { _ = service.Close() },
	})
	service.app = app
	window := app.Window.NewWithOptions(application.WebviewWindowOptions{
		Title: "Altiveil · UnityExplorer Installer", Width: 520, Height: 910,
		MinWidth: 460, MinHeight: 760, URL: "/", EnableFileDrop: true,
		BackgroundColour: application.NewRGB(25, 29, 28),
		Windows:          application.WindowsWindow{Theme: application.Dark, DisableIcon: true},
	})
	service.window = window
	window.RegisterHook(events.Common.WindowClosing, func(event *application.WindowEvent) {
		if service.busy.Load() {
			event.Cancel()
			app.Event.Emit("engine-log", "処理中です。完了してから閉じてください。")
		}
	})
	window.OnWindowEvent(events.Common.WindowFilesDropped, func(event *application.WindowEvent) {
		files := event.Context().DroppedFiles()
		if !service.busy.Load() && len(files) == 1 {
			app.Event.Emit("game-drop", files[0])
		}
	})
	return app.Run()
}
