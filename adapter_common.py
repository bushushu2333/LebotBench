"""Shared one-shot CLI transport. All external diagnostics are private to the child."""
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import challenges

_LIMIT = 128 * 1024
_WINDOWS_JOB = None


def _job():
    """Join a non-inheritable kill-on-close job before the CLI can create a child.

    This process is a one-shot adapter. Its handle closes on exit, including
    forced termination. Fail closed if Windows policy blocks the nested job.
    """
    from ctypes import wintypes as wt

    global _WINDOWS_JOB
    if _WINDOWS_JOB is not None:
        return
    u64, size = ctypes.c_uint64, ctypes.c_size_t

    class Basic(ctypes.Structure):
        _fields_ = [('time', u64 * 2), ('flags', wt.DWORD), ('working_set', size * 2),
                    ('count', wt.DWORD), ('mask', size), ('pri', wt.DWORD), ('sched', wt.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [('basic', Basic), ('io', u64 * 6), ('memory', size * 4)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [wt.LPVOID, wt.LPCWSTR]
    kernel.CreateJobObjectW.restype = wt.HANDLE
    kernel.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, wt.LPVOID, wt.DWORD]
    kernel.GetCurrentProcess.restype = wt.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
    limits = Extended()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    handle = kernel.CreateJobObjectW(None, None)
    if (not handle or not kernel.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            or not kernel.AssignProcessToJobObject(handle, kernel.GetCurrentProcess())):
        raise OSError
    _WINDOWS_JOB = handle


def _validate(msg):
    if (not isinstance(msg, dict) or set(msg) != {'model', 'id', 'prompt', 'timeout', 'max_usd'} or
            type(msg['timeout']) is not int or not 1 <= msg['timeout'] <= 3600 or
            type(msg['model']) is not str or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:/@+-]{0,149}', msg['model'])):
        raise ValueError
    # Only benchmark-generated public prompts. No extra commands or arbitrary file inputs.
    task_id = msg['id']
    if not any(t['id'] == task_id and t['prompt'] == msg['prompt'] for t in challenges.catalog()):
        raise ValueError
    if msg['max_usd'] is not None:
        raise ValueError


def _run(args, prompt, timeout, output, file_output):
    win = os.name == 'nt'
    outer = not win and os.environ.get('LEBOTBENCH_ADAPTER_GROUP') == '1' and os.getpgrp() == os.getpid()
    if win:
        _job()
    # The top-level runner owns its POSIX process group and timeout. Independent
    # invocations instead get a dedicated child session we can terminate here.
    env = os.environ.copy()
    env.pop('LEBOTBENCH_API_KEY', None)
    env.pop('LEBOTBENCH_ADAPTER_GROUP', None)
    deadline = time.monotonic() + timeout - min(2, timeout * .25)
    with tempfile.TemporaryFile() as source, tempfile.TemporaryFile() as response:
        source.write(prompt.encode('utf8'))
        source.seek(0)
        proc = subprocess.Popen(args, stdin=source, stdout=subprocess.DEVNULL if file_output else response,
                                stderr=subprocess.DEVNULL, env=env, start_new_session=not win and not outer,
                                creationflags=subprocess.CREATE_NO_WINDOW if win else 0)
        try:
            if proc.wait(timeout=timeout + 1 if outer else max(0, deadline-time.monotonic())):
                raise ValueError
        finally:
            if not win and not outer:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            elif not outer and proc.poll() is None:
                proc.kill()
            elif outer and proc.poll() is None:
                # Backstop if the supervisor disappeared. Only our own session.
                os.killpg(os.getpid(), signal.SIGKILL)
            proc.wait()
        if file_output:
            if output.is_symlink() or not output.is_file():
                raise ValueError
            with output.open('rb') as f:
                raw = f.read(_LIMIT + 1)
        else:
            response.seek(0)
            raw = response.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise ValueError
        if file_output:
            return raw.decode('utf8').strip()
        obj = json.loads(raw)
        if (not isinstance(obj, dict) or obj.get('type') != 'result' or
                obj.get('subtype') != 'success' or obj.get('is_error') is not False):
            raise ValueError
        return obj['result']


def entry(name, command, *, file_output):
    try:
        raw = sys.stdin.buffer.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise ValueError
        msg = json.loads(raw)
        _validate(msg)
        exe = shutil.which(name + ('.exe' if os.name == 'nt' else ''))
        if not exe:
            raise FileNotFoundError
        with tempfile.TemporaryDirectory(prefix='response-', dir='.') as work:
            output = Path(work).resolve() / 'reply.txt'
            answer = _run([exe, *command(msg['model'], output)], msg['prompt'], msg['timeout'], output, file_output)
        # Do not pass through CLI messages, raw provider data or diagnostics.
        # An ill-formed submission still reaches the judge as a format failure.
        try:
            challenges._answer(answer, challenges.CASES[msg['id']])
        except (ValueError, RecursionError, SyntaxError, OverflowError):
            answer = '{}'
        result = {'answer': answer}
    except subprocess.TimeoutExpired:
        result = {'error': '工具超时'}
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        result = {'error': '工具不可用、参数不支持或没有返回有效结果'}
    print(json.dumps(result), flush=True)
