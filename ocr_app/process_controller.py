"""Chạy và dừng các chương trình OCR bên ngoài một cách có kiểm soát."""

from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Sequence
from pathlib import Path

from .subprocess_utils import hidden_subprocess_kwargs


class ExternalProcessStopped(Exception):
    """Tiến trình bị dừng theo yêu cầu của người dùng."""


class ExternalProcessFailed(Exception):
    """Tiến trình kết thúc với mã lỗi khác 0."""

    def __init__(self, command: Sequence[str], returncode: int, detail: str) -> None:
        super().__init__(detail)
        self.command = tuple(command)
        self.returncode = returncode
        self.detail = detail


class ProcessController:
    """Theo dõi process hiện tại để Pause/Cancel có thể dừng ngay."""

    POLL_SECONDS = 0.1

    def __init__(self, stop_event: threading.Event | None = None) -> None:
        self.stop_event = stop_event or threading.Event()
        self._lock = threading.Lock()
        self._active: subprocess.Popen[bytes] | None = None

    def request_stop(self) -> None:
        self.stop_event.set()
        with self._lock:
            process = self._active
        if process is not None and process.poll() is None:
            # Không wait trên Tk main thread. Worker sẽ thu hồi process ở vòng
            # poll kế tiếp (tối đa khoảng 0,1 giây).
            try:
                process.terminate()
            except OSError:
                pass

    def run(
        self,
        command: Sequence[str | Path],
        *,
        timeout: float,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        if self.stop_event.is_set():
            raise ExternalProcessStopped()

        args = [str(value) for value in command]
        process = subprocess.Popen(
            args,
            cwd=str(cwd) if cwd else None,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **hidden_subprocess_kwargs(),
        )
        with self._lock:
            self._active = process

        started = time.monotonic()
        try:
            while True:
                try:
                    stdout, stderr = process.communicate(timeout=self.POLL_SECONDS)
                    break
                except subprocess.TimeoutExpired:
                    if self.stop_event.is_set():
                        self._terminate(process)
                        process.communicate()
                        raise ExternalProcessStopped()
                    if time.monotonic() - started >= timeout:
                        self._terminate(process)
                        stdout, stderr = process.communicate()
                        raise subprocess.TimeoutExpired(
                            args, timeout, output=stdout, stderr=stderr
                        )
        finally:
            with self._lock:
                if self._active is process:
                    self._active = None

        completed = subprocess.CompletedProcess(
            args=args,
            returncode=process.returncode,
            stdout=stdout,
            stderr=stderr,
        )
        # request_stop() có thể kết thúc process giữa hai lần poll; khi đó
        # communicate() trả về ngay trước khi nhánh timeout kịp thấy event.
        if self.stop_event.is_set():
            raise ExternalProcessStopped()
        if completed.returncode != 0:
            detail_bytes = completed.stderr or completed.stdout
            detail = detail_bytes.decode("utf-8", errors="replace").strip()
            raise ExternalProcessFailed(args, completed.returncode, detail)
        return completed

    @staticmethod
    def _terminate(process: subprocess.Popen[bytes]) -> None:
        try:
            process.terminate()
            process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            try:
                process.kill()
            except OSError:
                pass
