//go:build !windows

package engine

import "os/exec"

type processTree struct{}

func (t *processTree) Terminate() error { return nil }

func (t *processTree) Close() error { return nil }

func hideWindow(cmd *exec.Cmd) {}

func attachProcessTree(cmd *exec.Cmd) *processTree { return nil }
