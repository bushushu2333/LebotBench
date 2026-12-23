// LebotBench starts the bundled interpreter without using a shell or system Python.
package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"time"
)

// Cache files are private to the current user and do not require a writable bundle.
func openLog() *os.File {
	name := "LebotBench-" + time.Now().Format("20060102-150405") + "-*.log"
	if root, err := os.UserCacheDir(); err == nil && filepath.IsAbs(root) {
		dir := filepath.Join(root, "LebotBench", "logs")
		if os.MkdirAll(dir, 0700) == nil {
			if f, err := os.CreateTemp(dir, name); err == nil {
				return f
			}
		}
	}
	// A full or read-only cache must not stop the test.
	f, _ := os.CreateTemp("", name)
	return f
}

// A GUI application may have no console, or a caller may close a redirected
// stream before Python exits. Keep draining its output for the remaining sink.
type optionalWriter struct{ io.Writer }

func (w optionalWriter) Write(p []byte) (int, error) {
	_, _ = w.Writer.Write(p)
	return len(p), nil
}

func commandLine(args []string) bool {
	for _, arg := range args {
		switch arg {
		case "--no-open", "--help", "-h":
			return true
		}
	}
	return false
}

func run(args []string) int {
	cli := commandLine(args)
	if cli {
		attachParentConsole()
	}
	log := openLog()
	var sink io.Writer = io.Discard
	var path string
	if log != nil {
		defer log.Close()
		sink = log
		path = log.Name()
	}
	fail := func(reason string, err error, code int) int {
		message := "LebotBench 未能完成测试。\n\n" + reason
		fmt.Fprintf(sink, "\n%s\n%v\n", reason, err)
		if log != nil {
			_ = log.Sync()
			message += "\n\n详细日志保存在\n" + path
		} else {
			message += "\n\n无法写入日志。请检查可用空间和临时文件夹权限。\n" + err.Error()
		}
		fmt.Fprintln(os.Stderr, message)
		if !cli {
			showError(message, path)
		}
		return code
	}
	exe, err := os.Executable()
	if err != nil {
		return fail("无法找到启动器，请完整解压下载包后再运行。", err, 1)
	}
	root, err := filepath.Abs(filepath.Join(filepath.Dir(exe), "resources"))
	if err != nil {
		return fail("无法确定程序位置。请将程序移至本地文件夹后重试。", err, 1)
	}
	python := filepath.Join(root, "python", interpreter)
	script := filepath.Join(root, "app", "desktop.py")
	for _, file := range []string{python, script} {
		stat, err := os.Stat(file)
		if err == nil && !stat.Mode().IsRegular() {
			err = errors.New("expected a regular file")
		}
		if err != nil {
			return fail("缺少或无法读取 "+filepath.Base(file)+"。请完整解压下载包，并保留 resources 文件夹。", fmt.Errorf("%s: %w", file, err), 1)
		}
	}

	argv := append([]string{"-I", "-B", "-X", "utf8", script}, args...)
	cmd := exec.Command(python, argv...)
	cmd.Env = append(os.Environ(), "LEBOTBENCH_DESKTOP_MODE=1", "LEBOTBENCH_LOG_FILE="+path)
	configure(cmd)
	// In desktop mode use file handles directly so opening the report in a
	// long-lived browser cannot keep the launcher waiting on an inherited pipe.
	cmd.Stdout, cmd.Stderr = sink, sink
	if cli || log == nil {
		cmd.Stdout = io.MultiWriter(optionalWriter{sink}, optionalWriter{os.Stdout})
		cmd.Stderr = io.MultiWriter(optionalWriter{sink}, optionalWriter{os.Stderr})
		cmd.WaitDelay = 3 * time.Second
	}
	err = cmd.Run()
	if err == nil || errors.Is(err, exec.ErrWaitDelay) {
		return 0
	}
	var exit *exec.ExitError
	if errors.As(err, &exit) {
		code := exit.ExitCode()
		if code <= 0 {
			code = 1
		}
		return fail("请检查可用内存和磁盘空间，并确认报告文件夹可以写入。日志记录了具体原因。", err, code)
	}
	return fail("无法启动随包运行环境。请确认下载版本匹配这台电脑，并检查解压目录的执行权限。", err, 1)
}

func main() { os.Exit(run(os.Args[1:])) }
