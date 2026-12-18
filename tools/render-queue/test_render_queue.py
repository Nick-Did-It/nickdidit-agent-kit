"""Unit tests for standalone render_queue.py."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import render_queue as rq  # noqa: E402


def mk(pid, ppid, stat, age, cmd):
    return rq.Proc(pid, ppid, stat, age, cmd)


class RenderQueueTest(unittest.TestCase):
    def test_kind_classification(self):
        self.assertEqual(rq.kind("/Applications/Blender.app/Contents/MacOS/Blender -b scene.blend -a"), "pause")
        self.assertIsNone(rq.kind("/Applications/Blender.app/Contents/MacOS/Blender scene.blend"))
        self.assertEqual(rq.kind("ffmpeg -i in.mp4 out.mp4"), "pause")
        self.assertEqual(rq.kind("python3 -m demucs song.wav"), "pause")
        self.assertEqual(rq.kind("node render_film.mjs"), "held")
        self.assertEqual(rq.kind("node ./node_modules/.bin/remotion render Main out.mp4"), "held")
        self.assertIsNone(rq.kind("python3 render_queue.py --status"))
        self.assertEqual(rq.kind("ffmpeg -i /tmp/render-queue-test-1/a.mp4 out.mp4"), "exempt")

    def test_oldest_blender_runs_newer_pauses(self):
        procs = {
            10: mk(10, 1, "R", 400, "blender -b first.blend -a"),
            20: mk(20, 1, "R", 120, "blender -b second.blend -a"),
        }
        jobs = rq.find_jobs(procs, own_pid=999, lsof=lambda _: "")
        actions = rq.plan(jobs)
        self.assertEqual([(a, j.top.pid) for a, j in actions], [("pause", 20)])

    def test_resumes_oldest_paused_when_slot_clears(self):
        procs = {
            20: mk(20, 1, "T", 300, "blender -b second.blend -a"),
            30: mk(30, 1, "T", 100, "blender -b third.blend -a"),
        }
        jobs = rq.find_jobs(procs, own_pid=999, lsof=lambda _: "")
        actions = rq.plan(jobs)
        self.assertEqual([(a, j.top.pid) for a, j in actions], [("resume", 20)])

    def test_young_ffmpeg_is_left_alone(self):
        procs = {
            10: mk(10, 1, "R", 400, "blender -b first.blend -a"),
            20: mk(20, 1, "R", 30, "ffmpeg -i in.mp4 thumb.jpg"),
        }
        jobs = rq.find_jobs(procs, own_pid=999, lsof=lambda _: "")
        self.assertEqual([j.top.pid for j in jobs], [10])
        self.assertEqual(rq.plan(jobs), [])

    def test_held_render_keeps_running_and_pauses_blender(self):
        procs = {
            10: mk(10, 1, "R", 500, "blender -b first.blend -a"),
            20: mk(20, 1, "R", 60, "node render_film.mjs"),
        }
        jobs = rq.find_jobs(procs, own_pid=999, lsof=lambda _: "")
        actions = rq.plan(jobs)
        self.assertEqual([(a, j.top.pid) for a, j in actions], [("pause", 10)])

    def test_piped_ffmpeg_processes_join_into_one_job(self):
        procs = {
            5: mk(5, 1, "S", 500, "zsh -c ffmpeg | ffmpeg"),
            10: mk(10, 5, "R", 250, "ffmpeg -i a.mp4 -f rawvideo -"),
            20: mk(20, 5, "R", 249, "ffmpeg -f rawvideo -i - out.mp4"),
        }
        lsof_out = "\n".join([
            "p10", "f1", "tPIPE", "d0xaaa", "n->0xbbb",
            "p20", "f0", "tPIPE", "d0xbbb", "n->0xaaa",
        ])
        jobs = rq.find_jobs(procs, own_pid=999, lsof=lambda _: lsof_out)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(sorted(p.pid for p in jobs[0].members), [10, 20])
        self.assertEqual(rq.plan(jobs), [])

    def test_quick_lane_pauses_running_blender(self):
        procs = {
            10: mk(10, 1, "R", 400, "blender -b big.blend -a"),
            50: mk(50, 1, "S", 10, "python3 wrapper.py"),
            51: mk(51, 50, "R", 9, "blender -b preview.blend -f 1"),
        }
        jobs = rq.find_jobs(procs, own_pid=999, quick={"pid": 50, "job": "preview", "cap": 300}, lsof=lambda _: "")
        actions = rq.plan(jobs)
        self.assertEqual([(a, j.top.pid) for a, j in actions], [("pause", 10)])


if __name__ == "__main__":
    unittest.main()
