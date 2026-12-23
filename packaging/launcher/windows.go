//go:build windows

package main

import (
	"os"
	"os/exec"
	"syscall"
	"unsafe"
)

const interpreter = "python.exe"

func configure(cmd *exec.Cmd) {
	// A hidden console is inherited by the Python worker pool and test
	// subprocesses. CREATE_NO_WINDOW alone can cause each child to open its own.
	const createNewConsole = 0x00000010
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNewConsole}
}

// The GUI subsystem doesn't attach to a terminal on startup. Preserve any
// existing redirected pipes and only request the caller's existing console.
func attachParentConsole() {
	valid := func(f *os.File) bool {
		if f == nil || f.Fd() == 0 {
			return false
		}
		_, err := syscall.GetFileType(syscall.Handle(f.Fd()))
		return err == nil
	}
	out, errOut := valid(os.Stdout), valid(os.Stderr)
	if out && errOut {
		return
	}
	const parentProcess = 0xffffffff
	attach := syscall.NewLazyDLL("kernel32.dll").NewProc("AttachConsole")
	if ok, _, _ := attach.Call(parentProcess); ok == 0 {
		return
	}
	if !out {
		if f, err := os.OpenFile("CONOUT$", os.O_WRONLY, 0); err == nil {
			os.Stdout = f
		}
	}
	if !errOut {
		if f, err := os.OpenFile("CONOUT$", os.O_WRONLY, 0); err == nil {
			os.Stderr = f
		}
	}
}

func showError(message, _ string) {
	title, _ := syscall.UTF16PtrFromString("LebotBench")
	body, _ := syscall.UTF16PtrFromString(message)
	box := syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW")
	if box.Find() == nil {
		const errorIconForeground = 0x10 | 0x10000
		box.Call(0, uintptr(unsafe.Pointer(body)), uintptr(unsafe.Pointer(title)), errorIconForeground)
	}
}
