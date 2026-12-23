//go:build !windows

package main

import (
	"os"
	"os/exec"
)

const interpreter = "bin/python3.12"

func attachParentConsole()  {}
func configure(_ *exec.Cmd) {}

func showError(message, logPath string) {
	if os.Getenv("DISPLAY") == "" && os.Getenv("WAYLAND_DISPLAY") == "" {
		return
	}
	// Use whichever desktop is already installed. No shell, downloads,
	// background services or terminal emulator are needed.
	dialogs := [][]string{
		{"zenity", "--error", "--no-markup", "--title=LebotBench", "--width=470", "--text", message},
		{"kdialog", "--title", "LebotBench", "--error", message},
		{"xmessage", "-center", "-title", "LebotBench", "-buttons", "OK:0", message},
		{"notify-send", "-u", "critical", "LebotBench", message},
	}
	for _, args := range dialogs {
		if err := exec.Command(args[0], args[1:]...).Run(); err == nil {
			return
		} else if exit, ok := err.(*exec.ExitError); ok && exit.ExitCode() == 1 {
			// A user can close a dialog with Escape.
			return
		}
	}
	if logPath != "" {
		// On minimal installations, open the plain-text log in the default viewer.
		_ = exec.Command("xdg-open", logPath).Run()
	}
}
