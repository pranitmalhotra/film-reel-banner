"""Tests for the film-reel-banner skill. Run: python3 -m unittest discover -s tests -v

Needs ffmpeg + Pillow + numpy for the end-to-end tests (they skip if missing).
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "film-reel-banner"
REEL_PY = SKILL / "scripts" / "reel.py"

spec = importlib.util.spec_from_file_location("reel", REEL_PY)
reel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reel)

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
CAN_BUILD = HAVE_FFMPEG and reel.HAVE_IMAGING


def run(*args):
    p = subprocess.run([sys.executable, str(REEL_PY), *map(str, args)], capture_output=True, text=True)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        raise AssertionError(f"not JSON (exit {p.returncode}):\n{p.stdout}\n{p.stderr[-800:]}")


def make_video(path: Path, aspect: float, seconds_per_shot=6):
    """Synthetic film: distinct 'shots' of the given aspect ratio inside a 640x360 container."""
    w = 640 if aspect >= 16 / 9 else int(round(360 * aspect / 2)) * 2
    h = int(round(w / aspect / 2)) * 2
    sources = ["testsrc2", "mandelbrot", "smptehdbars", "gradients=speed=0.05", "life=ratio=0.2",
               "testsrc", "rgbtestsrc", "gradients=c0=red:c1=blue:speed=0.1", "mandelbrot=start_scale=0.5",
               "life=mold=10:ratio=0.1:death_color=#202060:life_color=#e0c080", "cellauto=rule=110",
               "gradients=speed=0.02"]
    args, chain = [], ""
    for i, src in enumerate(sources):
        sep = ":" if "=" in src else "="
        args += ["-f", "lavfi", "-t", str(seconds_per_shot), "-i", f"{src}{sep}size={w}x{h}:rate=24"]
        chain += f"[{i}:v]setsar=1,format=yuv420p[v{i}];"
    chain += "".join(f"[v{i}]" for i in range(len(sources)))
    chain += f"concat=n={len(sources)}:v=1:a=0,pad=640:360:(ow-iw)/2:(oh-ih)/2:black[out]"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", chain,
                        "-map", "[out]", "-c:v", "libx264", "-preset", "ultrafast", "-g", "48", str(path)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


class SkillFiles(unittest.TestCase):
    def setUp(self):
        self.text = (SKILL / "SKILL.md").read_text()
        m = re.match(r"^---\n(.*?)\n---\n", self.text, re.S)
        self.assertIsNotNone(m, "SKILL.md needs YAML frontmatter")
        self.front = dict(re.findall(r"^([a-z-]+):\s*(.*)$", m.group(1), re.M))

    def test_frontmatter(self):
        self.assertEqual(self.front["name"], SKILL.name)
        self.assertLessEqual(len(self.front["description"]), 1024)
        self.assertNotRegex(self.front["description"], r"[<>]")
        self.assertLessEqual(set(self.front), {"name", "description", "license", "compatibility", "metadata"})

    def test_description_matches_plugin_tagline(self):
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(self.front["description"], plugin["description"])

    def test_body_is_lean(self):
        self.assertLess(len(self.text.splitlines()), 500)

    def test_referenced_files_exist(self):
        for rel in set(re.findall(r"(?:references|scripts)/[\w.\-]+", self.text)):
            self.assertTrue((SKILL / rel).exists(), f"SKILL.md mentions missing file {rel}")

    def test_skill_does_not_ask_for_pacing(self):
        self.assertNotRegex(self.text, r"Run length:|Frames per banner:")

    def test_versions_agree(self):
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(plugin["version"], reel.VERSION)


class Pacing(unittest.TestCase):
    def test_frames_per_banner_by_aspect(self):
        expect = {1.0: 5, 1.33: 5, 1.37: 5, 1.5: 4, 16 / 9: 4, 1.85: 4, 2.0: 3, 2.39: 3, 2.76: 3}
        for aspect, k in expect.items():
            self.assertEqual(reel.auto_k(aspect), k, f"aspect {aspect}")

    def test_frames_stay_readable_and_inside_the_banner(self):
        for aspect in (1.0, 1.33, 1.78, 1.85, 2.0, 2.39, 2.76):
            k = reel.auto_k(aspect)
            f = reel.fit(aspect, k)
            self.assertGreaterEqual(f["frame_h"], 159, aspect)
            self.assertLessEqual(f["strip_h"], reel.BANNER_H * 0.72 + 1, aspect)
            self.assertGreaterEqual(f["sliver"], 40, aspect)
            used = k * f["cell_w"] + (k + 1) * f["gap"] + 2 * f["sliver"]
            self.assertAlmostEqual(used, reel.BANNER_W, delta=k * 1.5 + 4)

    def test_days_are_bounded(self):
        for span in (120, 780, 2700, 5400, 7200, 10800):
            for k in (3, 4, 5):
                d = reel.auto_days(span, k)
                self.assertTrue(reel.MIN_DAYS <= d <= reel.MAX_DAYS)
        self.assertEqual(reel.auto_days(10 ** 6, 3), reel.MAX_DAYS)


class Stalling(unittest.TestCase):
    """Daily commands only: plain Python, no imaging."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="reel-stall-"))
        (self.dir / reel.CONFIG).write_text(json.dumps({"title": "t", "frames_per_banner": 4, "total_frames": 25}))
        self.state({"schema": 1, "last_posted_day": 3, "last_posted_at": None,
                    "last_posted_date": reel.today(None)})

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def state(self, st=None):
        p = self.dir / reel.STATE
        if st is not None:
            p.write_text(json.dumps(st))
        return json.loads(p.read_text())

    def test_posted_today_is_healthy(self):
        res = run("status", self.dir)
        self.assertEqual((res["days_since_last_post"], res["warning"]), (0, None))

    def test_days_without_a_post_warn(self):
        import datetime as dt
        st = self.state()
        st["last_posted_date"] = (dt.date.today() - dt.timedelta(days=3)).isoformat()
        self.state(st)
        self.assertIn("3 days", run("status", self.dir)["warning"])

    def test_repeated_failures_warn_and_a_post_clears_them(self):
        self.assertFalse(run("mark-failed", self.dir, "--day", 7, "--reason", "x")["ok"])
        first = run("mark-failed", self.dir, "--day", 4, "--reason", "signed-out")
        self.assertEqual((first["failed_attempts"], first["warning"]), (1, None))
        second = run("mark-failed", self.dir, "--day", 4, "--reason", "unverified")
        self.assertEqual(second["failed_attempts"], 2)
        self.assertIn("Day 4 has failed 2 times", second["warning"])
        self.assertEqual(self.state()["last_posted_day"], 3, "a failure must never advance the reel")
        run("mark-posted", self.dir, "--day", 4)
        res = run("status", self.dir)
        self.assertEqual((res["failed_attempts"], res["warning"]), (0, None))
        log = [json.loads(l) for l in (self.dir / reel.LOG).read_text().splitlines()]
        self.assertEqual([e.get("failed", False) for e in log], [True, True, False])


@unittest.skipUnless(reel.HAVE_IMAGING, "needs Pillow and numpy")
class FilmLook(unittest.TestCase):
    def frame(self, noise=0.0):
        import numpy as np
        from PIL import Image
        g = np.tile(np.linspace(30, 230, 320, dtype=np.float32), (180, 1))
        g += np.random.default_rng(0).normal(0, noise, g.shape)
        return Image.fromarray(np.stack([g] * 3, -1).clip(0, 255).astype(np.uint8))

    def grain(self, im):
        import numpy as np
        a = np.asarray(im).astype(np.float32).mean(2)
        return float(np.abs(np.diff(a, axis=1)).mean())

    def test_same_frame_looks_the_same_every_day(self):
        # the overlap frame appears on two days; its grain and weave must match
        a, wa = reel.film_cell(self.frame(), 7)
        b, wb = reel.film_cell(self.frame(), 7)
        self.assertEqual(wa, wb)
        self.assertEqual(a.tobytes(), b.tobytes())
        self.assertNotEqual(a.tobytes(), reel.film_cell(self.frame(), 8)[0].tobytes())

    def test_grain_is_added_to_clean_frames_only_as_needed(self):
        clean, grainy = self.frame(), self.frame(noise=12)
        added_clean = self.grain(reel.film_cell(clean, 3)[0]) - self.grain(clean)
        added_grainy = self.grain(reel.film_cell(grainy, 3)[0]) - self.grain(grainy)
        self.assertGreater(added_clean, 2)
        self.assertLess(added_grainy, added_clean / 3)

    def test_black_and_white_stays_neutral_and_colour_gets_colour_grain(self):
        import numpy as np
        from PIL import Image
        bw = np.asarray(reel.film_cell(self.frame(), 3)[0]).astype(int)
        self.assertTrue((bw[..., 0] == bw[..., 1]).all() and (bw[..., 1] == bw[..., 2]).all())
        flat = Image.new("RGB", (320, 180), (170, 110, 60))
        out = np.asarray(reel.film_cell(flat, 3)[0]).astype(float)
        self.assertGreater((out[..., 0] - out[..., 2]).std(), 3)  # layers vary independently

    def test_weave_stays_small(self):
        for idx in range(200):
            dx, dy = reel.film_cell(self.frame(), idx)[1]
            self.assertTrue(abs(dx) <= 2 and abs(dy) <= 2)


@unittest.skipUnless(CAN_BUILD, "needs ffmpeg, Pillow and numpy")
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="reel-test-"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def build_and_play(self, name, aspect, expect_k):
        video = self.tmp / f"{name}.mp4"
        make_video(video, aspect)
        folder = self.tmp / f"{name}-reel"
        init = run("init", video, folder, "--title", name)
        self.assertEqual(init["frames_per_banner"], expect_k)
        self.assertTrue(reel.MIN_DAYS <= init["days"] <= reel.MAX_DAYS)
        self.assertIn("frames per banner", init["summary"])
        # letterbox / pillarbox bars were found, so the aspect is the picture's, not the container's
        self.assertAlmostEqual(init["aspect"], aspect, delta=0.06)

        build = subprocess.run([sys.executable, str(REEL_PY), "build", str(folder)], capture_output=True, text=True)
        self.assertEqual(build.returncode, 0, build.stderr[-800:])
        verify = run("verify", folder)
        self.assertTrue(verify["ok"], verify["problems"])
        self.assertLessEqual(verify["max_banner_kb"], 120)
        self.assertTrue((folder / "preview.jpg").exists())
        self.assertTrue((folder / "reel.py").exists(), "reel folder must carry its own reel.py")

        # play the whole run, using the copy that lives in the reel folder
        days = init["days"]
        for d in range(1, days + 1):
            nxt = json.loads(subprocess.run([sys.executable, str(folder / "reel.py"), "next", str(folder),
                                             "--allow-same-day"], capture_output=True, text=True).stdout)
            self.assertEqual((nxt["action"], nxt["day"]), ("post", d))
            self.assertTrue(Path(nxt["banner"]).exists())
            run("mark-posted", folder, "--day", d)
        self.assertEqual(run("next", folder, "--allow-same-day")["action"], "finished")
        return folder

    def test_scope_film(self):
        self.build_and_play("scope", 2.39, 3)

    def test_widescreen_film(self):
        self.build_and_play("wide", 16 / 9, 4)

    def test_academy_film(self):
        self.build_and_play("academy", 4 / 3, 5)

    def test_look_can_be_switched_without_losing_progress(self):
        video = self.tmp / "look.mp4"
        make_video(video, 16 / 9)
        folder = self.tmp / "look-reel"
        self.assertEqual(run("init", video, folder)["look"], "film")
        subprocess.run([sys.executable, str(REEL_PY), "build", str(folder)], capture_output=True, check=True)
        film = (folder / "banners" / "day-0002.jpg").read_bytes()
        run("mark-posted", folder, "--day", 1)
        self.assertEqual(run("render", folder, "--look", "clean")["look"], "clean")
        self.assertNotEqual((folder / "banners" / "day-0002.jpg").read_bytes(), film)
        self.assertEqual(json.loads((folder / "reel.json").read_text())["look"], "clean")
        self.assertEqual(json.loads((folder / "state.json").read_text())["last_posted_day"], 1)
        self.assertTrue(run("verify", folder)["ok"])

    def test_out_of_order_day_is_refused(self):
        video = self.tmp / "order.mp4"
        make_video(video, 16 / 9)
        folder = self.tmp / "order-reel"
        self.assertTrue(run("init", video, folder)["ok"])
        self.assertFalse(run("mark-posted", folder, "--day", 3)["ok"])
        self.assertTrue(run("mark-posted", folder, "--day", 1)["ok"])
        self.assertEqual(run("next", folder)["action"], "skip")  # already posted today

    def test_find_lists_videos_in_downloads(self):
        downloads = self.tmp / "Downloads"
        (downloads / "Movies").mkdir(parents=True)
        make_video(downloads / "Movies" / "Some Film (1922).mp4", 4 / 3, seconds_per_shot=3)
        (downloads / "notes.txt").write_text("not a video")
        (downloads / "partial.mp4.crdownload").write_bytes(b"0" * 1000)
        res = run("find", downloads, "--min-mb", 0)
        self.assertEqual([v["name"] for v in res["videos"]], ["Some Film (1922).mp4"])
        self.assertTrue(res["videos"][0]["maybe_still_downloading"])
        self.assertEqual(run("find", self.tmp / "nope")["ok"], False)

    def test_init_refuses_impossible_pacing(self):
        video = self.tmp / "short.mp4"
        make_video(video, 16 / 9, seconds_per_shot=6)
        res = run("init", video, self.tmp / "short-reel", "--days", "100", "--frames-per-banner", "6")
        self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main()
