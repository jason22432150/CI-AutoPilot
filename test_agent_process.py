import os
import subprocess
import sys
import tempfile
import threading
import unittest
from agent_process import run_cancellable, TurnCancelled

class TestAgentProcess(unittest.TestCase):
    def test_success(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run_cancellable([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                     cwd=directory, env=os.environ.copy(), input="test", timeout=10)
            self.assertEqual(result.returncode, 0)

    def test_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(subprocess.TimeoutExpired):
                run_cancellable([sys.executable, "-c", "import time; time.sleep(30)"],
                                cwd=directory, env=os.environ.copy(), input="", timeout=0.5)

    def test_cancel(self):
        with tempfile.TemporaryDirectory() as directory:
            cancel = threading.Event()
            timer = threading.Timer(0.5, cancel.set)
            timer.start()
            try:
                with self.assertRaises(TurnCancelled):
                    run_cancellable([sys.executable, "-c", "import time; time.sleep(30)"],
                                    cwd=directory, env=os.environ.copy(), input="", timeout=10, cancel=cancel)
            finally:
                timer.cancel()
                timer.join()
