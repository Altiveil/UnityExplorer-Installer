package main

import (
	"unsafe"

	"golang.org/x/sys/windows"
)

// A windowsgui binary has no console: startup failure must not disappear.
// This dialog is independent of WebView2, so it also works before Wails starts.
func showStartupError(message string) {
	title, _ := windows.UTF16PtrFromString("Altiveil · 起動できませんでした")
	body, err := windows.UTF16PtrFromString(message)
	if err != nil {
		body, _ = windows.UTF16PtrFromString("起動エラーが発生しました。再起動しても続く場合は配布元へ報告してください。")
	}
	dialog := windows.NewLazySystemDLL("user32.dll").NewProc("MessageBoxW")
	_, _, _ = dialog.Call(0, uintptr(unsafe.Pointer(body)), uintptr(unsafe.Pointer(title)), 0x10)
}
