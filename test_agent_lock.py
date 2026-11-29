import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from agent_lock import agent_lock, AgentBusy

class TestAgentLock(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "repo"
        self.workspace.mkdir()

    def test_conflicting_process_cannot_acquire_and_release_allows_retry(self):
        script = (
            "import sys\n"
            "from agent_lock import agent_lock, AgentBusy\n"
            "try:\n"
            "    with agent_lock(sys.argv[1], 'other/repo', 'other', sys.argv[2], 'other-session'):\n"
            "        pass\n"
            "except AgentBusy:\n"
            "    sys.exit(9)\n"
        )
        args = [sys.executable, "-c", script, str(self.root / "locks"), str(self.workspace)]
        with agent_lock(self.root / "locks", "owner/repo", "main", self.workspace, "session"):
            self.assertEqual(subprocess.run(args, timeout=15).returncode, 9)
        self.assertEqual(subprocess.run(args, timeout=15).returncode, 0)

    def test_partial_acquisition_released(self):
        other = self.root / "other"
        other.mkdir()
        with agent_lock(self.root / "locks", "owner/repo", "main", self.workspace, "session"):
            with self.assertRaises(AgentBusy):
                with agent_lock(self.root / "locks", "other/repo", "main", self.workspace, "different"):
                    self.fail("conflict must stop")
            with agent_lock(self.root / "locks", "other/repo", "main", other, "different"):
                pass

    def test_distinct_binding_can_run(self):
        other = self.root / "other"
        other.mkdir()
        with agent_lock(self.root / "locks", "owner/repo", "main", self.workspace, "session"):
            with agent_lock(self.root / "locks", "other/repo", "main", other, "different"):
                pass
