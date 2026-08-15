"""Night 01 diagnostic: reproduce the current parallel silence timeout.

This is intentionally a reproduction test, not a workaround.  The current
cancel-aware FFmpeg runner polls a child while both stdout and stderr are
PIPEs, but does not drain either pipe until the child exits.  A child that
emits more stderr than the Windows pipe buffer can hold therefore remains
blocked and is killed by the runner timeout.
"""

import sys
import threading
import time
import unittest

from silence_detection import SilenceDetectionError, _run


class Night01SilenceTimeoutReproductionTests(unittest.TestCase):
    def test_large_stderr_without_reader_reaches_current_timeout_path(self):
        command = [
            sys.executable,
            "-c",
            "import sys; sys.stderr.write('x' * 1048576); sys.stderr.flush()",
        ]
        started = time.monotonic()
        with self.assertRaisesRegex(SilenceDetectionError, "タイムアウト"):
            _run(command, timeout=1, cancel_event=threading.Event())
        self.assertLess(time.monotonic() - started, 5)


if __name__ == "__main__":
    unittest.main()
