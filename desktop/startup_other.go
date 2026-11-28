//go:build !windows

package main

// Non-Windows development builds already report the error on stderr.
func showStartupError(string) {}
