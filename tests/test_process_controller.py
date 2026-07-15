import sys
import threading
import time

from ocr_app.process_controller import ExternalProcessStopped, ProcessController


def test_active_process_can_be_stopped_without_waiting_for_completion() -> None:
    controller = ProcessController()
    outcome: list[BaseException] = []

    def run() -> None:
        try:
            controller.run(
                [sys.executable, "-c", "import time; time.sleep(30)"], timeout=35
            )
        except BaseException as exc:  # test captures the worker-thread result
            outcome.append(exc)

    thread = threading.Thread(target=run)
    started = time.monotonic()
    thread.start()
    time.sleep(0.3)
    controller.request_stop()
    thread.join(timeout=5)

    assert not thread.is_alive()
    assert time.monotonic() - started < 5
    assert len(outcome) == 1
    assert isinstance(outcome[0], ExternalProcessStopped)
