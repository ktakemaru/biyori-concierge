"""朝夕の印(2026-12-03): 定期実行の回は「どの予定の回か」(github.event.schedule の cron)で決める。手動の回は今までどおり起動した時刻。
2026-12-02 の朝の回(予定 4:27)は 14:02 に起動して evening になり、2026-12-03 の夕の回(予定 16:47)は 0:42 に起動して morning になった。"""
import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from helpers import FAKE_YAMA, tmpdir

from collect import run as R
from collect.common import JST, read_json
from collect.run import SCHEDULE_ENV, slot_of_run

ROOT = Path(__file__).resolve().parent.parent
LATE_MORNING = datetime(2026, 12, 2, 14, 2, tzinfo=JST)        # 朝の回が遅れて午後に動いた
LATE_EVENING = datetime(2026, 12, 3, 0, 42, tzinfo=JST)        # 夕の回が遅れて夜中に動いた


class SlotOfRun(unittest.TestCase):
    def test_schedule_uses_the_cron(self):
        self.assertEqual(slot_of_run(LATE_MORNING, "schedule", "27 19 * * *"), "morning")
        self.assertEqual(slot_of_run(LATE_EVENING, "schedule", "47 7 * * *"), "evening")
        self.assertEqual(slot_of_run(datetime(2026, 12, 2, 4, 40, tzinfo=JST), "schedule", "27 19 * * *"), "morning")   # 遅れない回も同じ

    def test_manual_run_uses_the_start_time(self):
        self.assertEqual(slot_of_run(LATE_MORNING, "workflow_dispatch", "27 19 * * *"), "evening")
        self.assertEqual(slot_of_run(LATE_EVENING, "workflow_dispatch", None), "morning")

    def test_unknown_cron_falls_back(self):
        for cron in (None, "", "*/5 * * * *", "27 19 * * 1", "x", "61 19 * * *", "27 24 * * *"):
            self.assertEqual(slot_of_run(LATE_MORNING, "schedule", cron), "evening", cron)


class CollectUsesTheEnv(unittest.TestCase):
    META = read_json(ROOT / "tests" / "fixtures" / "meta" / "before.json")

    def run_collect(self, trigger, cron):
        out = tmpdir(self) / "art"
        env = {"FAKE_YAMA": "ok", **({SCHEDULE_ENV: cron} if cron is not None else {})}
        with mock.patch.dict(os.environ, env), mock.patch.object(R, "now_jst", lambda: LATE_MORNING):
            if cron is None:
                os.environ.pop(SCHEDULE_ENV, None)
            r = R.collect(agents=["yamabiyori"], out_dir=out, checkouts={"yamabiyori": FAKE_YAMA}, pythons={"yamabiyori": sys.executable},
                          yama_limit=3, concierge_commit="0" * 40, trigger=trigger, meta_fetch=lambda ph: self.META)
        return r, read_json(out / "run.json")

    def test_late_morning_schedule_is_morning(self):
        r, j = self.run_collect("schedule", "27 19 * * *")
        self.assertEqual((r["slot"], j["slot"], j["trigger"]), ("morning", "morning", "schedule"))
        self.assertTrue(j["started_at"].startswith("2026-12-02T14:02"))                # 起動の時刻はそのまま

    def test_manual_is_by_start_time(self):
        r, j = self.run_collect("workflow_dispatch", None)
        self.assertEqual((j["slot"], j["trigger"]), ("evening", "workflow_dispatch"))


class WorkflowPassesTheCron(unittest.TestCase):
    def test_collect_yml_passes_event_schedule(self):
        t = (ROOT / ".github" / "workflows" / "collect.yml").read_text(encoding="utf-8")
        self.assertIn("BIYORI_SCHEDULE_CRON: ${{ github.event.schedule }}", t)
        self.assertIn('- cron: "27 19 * * *"', t)
        self.assertIn('- cron: "47 7 * * *"', t)


if __name__ == "__main__":
    unittest.main()
