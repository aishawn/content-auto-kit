"""Tests for the shot planner: the three rules that decide if a cut is watchable."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pipelines.config import KitError, Settings
from pipelines.manifest import load_manifest
from pipelines.steps.video_plan import MAX_SHOT_SECONDS, MIN_SHOT_SECONDS, plan_videos

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "neelpure-crystal-award" / "sku.json"


def temp_settings(root: Path) -> Settings:
    return Settings(
        var_dir=root,
        db_path=root / "content.db",
        assets_dir=root / "assets",
        exports_dir=root / "exports",
        provider_mode="mock",
        advidai_host="",
        advidai_api_key="",
        llm_base_url="",
        llm_api_key="",
        llm_model="",
        ffmpeg_path="ffmpeg",
        backend_media_base_url="",
    )


class VideoPlanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.settings = temp_settings(Path(self.tmp.name))
        self.manifest = load_manifest(EXAMPLE)

    def test_no_shot_repeats_within_a_video(self) -> None:
        edls = plan_videos(self.manifest, self.settings, "run_test", persist=False)
        self.assertEqual(len(edls), self.manifest.video_count)
        for edl in edls:
            assets = [shot.asset_path for shot in edl.shots]
            self.assertEqual(len(assets), len(set(assets)), f"video {edl.index} repeats a shot")

    def test_videos_are_not_identical(self) -> None:
        edls = plan_videos(self.manifest, self.settings, "run_test", persist=False)
        signatures = {tuple(shot.asset_path for shot in edl.shots) for edl in edls}
        self.assertEqual(len(signatures), len(edls), "every video should open on different footage")

    def test_duration_and_pacing_are_within_bounds(self) -> None:
        for edl in plan_videos(self.manifest, self.settings, "run_test", persist=False):
            self.assertGreaterEqual(edl.total_seconds, 15.0)
            self.assertLessEqual(edl.total_seconds, 30.0)
            for shot in edl.shots:
                self.assertGreaterEqual(shot.duration, MIN_SHOT_SECONDS)
                self.assertLessEqual(shot.duration, MAX_SHOT_SECONDS)

    def test_shortage_is_rejected_instead_of_looped(self) -> None:
        short = copy.deepcopy(self.manifest)
        short.assets = short.assets[:4]
        with self.assertRaises(KitError) as ctx:
            plan_videos(short, self.settings, "run_test", persist=False)
        self.assertIn("Not enough footage", str(ctx.exception))
        self.assertIn("Repeating shots is intentionally not allowed", str(ctx.exception))

    def test_absurd_inputs_are_clamped_not_obeyed(self) -> None:
        low = copy.deepcopy(self.manifest)
        low.target_video_seconds = 5
        low.shot_seconds = 1.0
        edl = plan_videos(low, self.settings, "run_test", persist=False)[0]
        self.assertGreaterEqual(edl.total_seconds, 15.0)
        self.assertGreaterEqual(edl.shots[0].duration, MIN_SHOT_SECONDS)

    def test_edl_is_persisted_as_json(self) -> None:
        edls = plan_videos(self.manifest, self.settings, "run_persist", persist=True)
        out = self.settings.assets_dir / self.manifest.client / self.manifest.sku / "run_persist" / "video"
        for edl in edls:
            path = out / f"edl-v{edl.index}.json"
            self.assertTrue(path.is_file(), f"missing {path}")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["shot_count"], len(edl.shots))
            self.assertIn("warnings", data)


if __name__ == "__main__":
    unittest.main()
