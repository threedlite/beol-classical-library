"""scripts/queue_handover.sh: the next queue starts only after the previous one exited on purpose with
nothing left to do (a `(stop_after)` or `the queue is done` note gained in its QUEUE.md), never after a
STOP file, a crash or before it started; a HANDOVER_BEFORE command runs in between, and its failure
does not keep the next queue from starting. Run as part of `python3 -m unittest discover -s tests`."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(KIT, "scripts", "queue_handover.sh")


class HandoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.frm = os.path.join(self.tmp, "from"); os.makedirs(self.frm)
        self.nxt = os.path.join(self.tmp, "next", "queue.json"); os.makedirs(os.path.dirname(self.nxt))
        self.started = os.path.join(self.tmp, "started")
        stub = os.path.join(self.tmp, "launcher.sh")
        with open(stub, "w") as fh: fh.write('#!/bin/bash\necho "$1" > "%s"\n' % self.started)
        self.env = {**os.environ, "HANDOVER_POLL": "0.1", "QUEUE_CONTINUOUS": stub}
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None: os.kill(p.pid, signal.SIGTERM); p.wait(5)      # the test's own process, by its exact pid
        shutil.rmtree(self.tmp)

    def start(self):
        p = subprocess.Popen(["bash", SCRIPT, os.path.join(self.frm, "queue.json"), self.nxt], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.procs.append(p); return p

    def note(self, text):
        with open(os.path.join(self.frm, "QUEUE.md"), "a") as fh: fh.write(f"\n2026-01-01 00:00 {text}\n")

    def wait_started(self, p, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            if os.path.exists(self.started): return p.communicate(timeout=5)[0]
            time.sleep(0.05)
        return None

    def test_starts_the_next_queue_after_a_stop_after_note_gained_since_it_began(self):
        self.note("stopped after old-item (stop_after)")        # an older note does not count
        p = self.start(); time.sleep(0.4)
        self.assertFalse(os.path.exists(self.started))
        self.note("stopped after tlg5026-iliad-scholia-2a (stop_after)")
        out = self.wait_started(p); self.assertIsNotNone(out, "the next queue was not started")
        self.assertEqual(open(self.started).read().strip(), self.nxt)
        self.assertIn("has not started yet (no pid file)", out); self.assertIn("finished and exited; starting", out)

    def test_starts_the_next_queue_when_the_previous_one_ran_out_of_work(self):
        p = self.start(); time.sleep(0.3)
        self.note("nothing pending in any pass; the queue is done")
        self.assertIsNotNone(self.wait_started(p))

    def test_a_stop_file_a_crash_or_a_live_queue_is_waited_for_not_replaced(self):
        with open(os.path.join(self.frm, "queue_continuous.pid"), "w") as fh: fh.write("999999999\n")   # a dead pid: the queue exited
        p = self.start()
        self.note("stopped on request (STOP file)"); self.note("stopped at preflight: ollama not reachable")
        time.sleep(0.6)
        self.assertIsNone(p.poll()); self.assertFalse(os.path.exists(self.started))
        # a live launcher keeps it waiting even after a note
        live = subprocess.Popen(["bash", "-c", "exec -a queue_continuous.sh sleep 30"]); self.procs.append(live)
        with open(os.path.join(self.frm, "queue_continuous.pid"), "w") as fh: fh.write(f"{live.pid}\n")
        self.note("stopped after x (stop_after)"); time.sleep(0.5)
        self.assertIsNone(p.poll()); self.assertFalse(os.path.exists(self.started))
        os.kill(live.pid, signal.SIGTERM); live.wait(5)                           # the queue is gone: the earlier note now counts
        self.assertIsNotNone(self.wait_started(p))

    def test_a_before_command_runs_after_the_finish_and_before_the_start_and_its_failure_does_not_stop_the_start(self):
        order = os.path.join(self.tmp, "order")
        stub = os.path.join(self.tmp, "launcher2.sh")
        with open(stub, "w") as fh: fh.write('#!/bin/bash\necho start >> "%s"\necho "$1" > "%s"\n' % (order, self.started))
        self.env = {**self.env, "QUEUE_CONTINUOUS": stub, "HANDOVER_BEFORE": f'echo before >> "{order}"; exit 3'}
        p = self.start(); time.sleep(0.3)
        self.note("nothing pending in any pass; the queue is done")
        out = self.wait_started(p); self.assertIsNotNone(out, "the next queue was not started")
        self.assertEqual(open(order).read().split(), ["before", "start"])
        self.assertIn("FAILED (rc=3)", out); self.assertIn("starting " + self.nxt, out)


if __name__ == "__main__":
    unittest.main()
