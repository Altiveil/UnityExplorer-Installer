package main

import (
	"strings"
	"testing"
)

func TestServiceExecuteRejectsDisallowedMethodsAndBusyState(t *testing.T) {
	service := &Service{}
	for _, method := range []string{"exec", "shell", "unknown", ""} {
		if _, err := service.Execute(method, nil); err == nil {
			t.Fatalf("expected disallowed method %q to fail", method)
		}
	}
	service.busy.Store(true)
	if _, err := service.Execute("hello", nil); err == nil {
		t.Fatal("expected overlapping Execute while busy to fail")
	}
	if _, err := service.Select("exe"); err == nil {
		t.Fatal("expected overlapping Select while busy to fail")
	}
	if ok, err := service.SaveReport("ok"); err == nil || ok {
		t.Fatal("expected overlapping SaveReport while busy to fail")
	}
}

func TestServiceSelectRejectsInvalidKindAndSaveReportRejectsOversize(t *testing.T) {
	service := &Service{}
	if _, err := service.Select("dll"); err == nil {
		t.Fatal("expected unknown Select kind to fail")
	}
	oversize := strings.Repeat("a", 16*1024*1024+1)
	if ok, err := service.SaveReport(oversize); err == nil || ok {
		t.Fatal("expected oversized report to fail before dialog")
	}
}
