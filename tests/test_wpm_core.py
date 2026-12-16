import contextlib
import datetime as dt
import errno
import importlib.util
import io
import os
import socket
import sys
import tempfile
import time
import types
import unittest
import unittest.mock

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
sys.path.insert(0, SCRIPTS)
import wpm_core as core  # noqa: E402

GAME_PATTERNS = [r"com\.nvidia\.geforcenow", r".*GeForce NOW.*"]
GAP_70 = 12000 / 70 / 1


def stream(n_chars, gap_ms, first_gap=None):
    """n_chars counted keys at a steady gap; first key after a break."""
    out = [core.encode(first_gap, True)]
    out += [core.encode(round(gap_ms), True) for _ in range(n_chars - 1)]
    return out


class CoreMath(unittest.TestCase):
    def setUp(self):
        self.s = core.default_settings()

    def test_steady_70_with_thinking_pauses(self):
        events = []
        for _ in range(10):
            events += stream(60, GAP_70, first_gap=5000)
        r = core.summarize(events, self.s)
        self.assertAlmostEqual(r["wpm"], 70, delta=0.5)
        self.assertEqual(r["bursts"], 10)
        self.assertEqual(r["chars"], 590)

    def test_end_trim_drops_read_over_then_enter(self):
        events = stream(40, 200) + [core.encode(800, True)]
        r = core.summarize(events, self.s)
        self.assertEqual(r["chars"], 39)
        self.assertEqual(r["active_ms"], 39 * 200)
        self.assertAlmostEqual(r["wpm"], 60, delta=0.01)

    def test_end_trim_default_is_the_last_key_only(self):
        self.assertEqual(self.s["end_trim_keys"], 1)
        tail = [core.encode(600, True), core.encode(200, True)]
        r = core.summarize(stream(40, 200) + tail, self.s)
        self.assertEqual(r["chars"], 41)
        self.assertEqual(r["active_ms"], 39 * 200 + 600 + 200)

    def test_end_trim_takes_up_to_three_keys(self):
        self.s["end_trim_keys"] = 3
        tail = [core.encode(600, True), core.encode(200, True), core.encode(200, True)]
        r = core.summarize(stream(40, 200) + tail, self.s)
        self.assertEqual(r["chars"], 39)
        r = core.summarize(stream(40, 200) + tail + [core.encode(200, True)], self.s)
        self.assertEqual(r["chars"], 43)

    def test_end_trim_mid_hesitation_still_counts(self):
        events = stream(20, 200) + [core.encode(800, True)] + [core.encode(200, True)] * 19
        self.assertEqual(core.summarize(events, self.s)["active_ms"], 19 * 200 + 800 + 19 * 200)

    def test_end_trim_keeps_deletion_penalty(self):
        events = stream(40, 200) + [core.encode(700, False)]
        r = core.summarize(events, self.s)
        self.assertEqual(r["chars"], 38)
        self.assertEqual(r["active_ms"], 39 * 200)

    def test_end_trim_off(self):
        self.s["end_trim_keys"] = 0
        r = core.summarize(stream(40, 200) + [core.encode(800, True)], self.s)
        self.assertEqual(r["chars"], 40)

    def test_live_does_not_drop_on_final_enter(self):
        events = stream(200, 200)
        before = core.live(events, self.s)
        self.assertAlmostEqual(core.live(events + [core.encode(900, True)], self.s), before)

    def test_short_burst_ignored(self):
        events = stream(3, 80)
        r = core.summarize(events, self.s)
        self.assertEqual(r["chars"], 0)
        self.assertIsNone(r["wpm"])

    def test_short_burst_counts_with_low_minimum(self):
        self.s["min_burst_keys"] = 3
        events = stream(4, 500 / 3)
        r = core.summarize(events, self.s)
        self.assertEqual(r["chars"], 3)
        self.assertAlmostEqual(r["wpm"], 72, delta=0.5)

    def test_backspace_takes_a_letter_back(self):
        events = stream(20, 200)
        events.insert(10, core.encode(200, False))
        r = core.summarize(events, self.s)
        self.assertEqual(r["chars"], 18)
        self.assertEqual(r["active_ms"], 20 * 200)

    def test_word_delete_takes_word_back(self):
        events = stream(30, 200) + [core.encode(300, -6)]
        self.assertEqual(core.summarize(events, self.s)["chars"], 29 - 6)

    def test_fix_after_pause_still_costs(self):
        events = stream(30, 200) + [core.encode(4000, -6)]
        self.assertEqual(core.summarize(events, self.s)["chars"], 29 - 6)
        events = stream(30, 200) + [core.encode(4000, False)] * 3
        self.assertEqual(core.summarize(events, self.s)["chars"], 29 - 3)

    def test_short_burst_fixing_itself_costs_nothing_extra(self):
        events = stream(30, 200) + stream(3, 200, first_gap=4000) + [core.encode(200, False)] * 2
        self.assertEqual(core.summarize(events, self.s)["chars"], 29)

    def test_net_never_below_zero(self):
        events = stream(12, 200) + [core.encode(200, -50)]
        r = core.summarize(events, self.s)
        self.assertEqual(r["chars"], 0)
        self.assertEqual(r["wpm"], 0)

    def test_old_backspace_encoding_reads_as_one(self):
        self.assertEqual(core.decode(-(170 + 1)), (170, -1))

    def test_backspace_does_not_count_toward_minimum(self):
        events = stream(5, 200) + [core.encode(200, False)] * 10
        self.assertEqual(core.summarize(events, self.s)["chars"], 0)

    def test_mashed_burst_is_dropped(self):
        mash = [core.encode(5000, True)] + [core.encode(g, True) for g in (0, 22, 45, 22, 0) * 20]
        r = core.summarize(mash, self.s)
        self.assertEqual((r["chars"], r["active_ms"], r["bursts"]), (0, 0, 0))
        self.assertIsNone(r["peak"])

    def test_mashing_does_not_set_the_peak(self):
        typing = stream(400, 150)
        mash = [core.encode(5000, True)] + [core.encode(g, True) for g in (0, 22, 45, 22, 0) * 400]
        r = core.summarize(typing + mash + stream(400, 150, first_gap=5000), self.s)
        self.assertAlmostEqual(r["peak"], 80, delta=0.5)
        self.assertAlmostEqual(r["wpm"], 80, delta=0.5)
        self.assertEqual(r["bursts"], 2)

    def test_fast_typing_with_rollover_is_not_mashing(self):
        events = [core.encode(5000, True)] + [core.encode(g, True) for g in (20, 110, 110) * 30]
        r = core.summarize(events, self.s)
        self.assertEqual(r["bursts"], 1)
        self.assertEqual(r["chars"], 90)
        self.assertAlmostEqual(r["wpm"], 150, delta=0.1)

    def test_mashed_burst_passes_on_only_extra_deletions(self):
        mash = [core.encode(5000, True)] + [core.encode(22, True)] * 19
        events = stream(30, 200) + mash + [core.encode(22, False)] * 25
        self.assertEqual(core.summarize(events, self.s)["chars"], 29 - 5)

    def test_live_ignores_mashing(self):
        events = stream(200, 200)
        before = core.live(events, self.s)
        mash = [core.encode(5000, True)] + [core.encode(22, True)] * 300
        self.assertAlmostEqual(core.live(events + mash, self.s), before)

    def test_mash_rule_is_part_of_the_history_signature(self):
        self.assertIn(f"-g{core.MASH_GAP_MS}-s40", core.math_signature(self.s))

    def test_word_tracker(self):
        w = core.WordTracker()
        self.assertEqual(w.word_delete(), 1)
        for word in ("hello", "big", "world"):
            for _ in word:
                w.typed(False)
            w.typed(True)
        self.assertEqual(w.word_delete(), 6)
        self.assertEqual(w.word_delete(), 4)
        w.typed(False); w.typed(False)
        w.erased(1)
        self.assertEqual(w.word_delete(), 1)
        w.erased(2)
        self.assertEqual(w.word_delete(), 4)
        self.assertEqual(w.word_delete(), 1)
        w.erased(5)
        w.typed(False); w.reset()
        self.assertEqual(w.word_delete(), 1)

    def test_word_tracker_caps(self):
        w = core.WordTracker()
        for _ in range(500):
            w.typed(False)
        self.assertEqual(w.word_delete(), 255)
        for _ in range(200):
            w.typed(False); w.typed(True)
        self.assertEqual(len(w.earlier), core.WordTracker.MAX_WORDS)

    def test_held_repeats(self):
        self.assertEqual(core.held_repeats(249, 250, 40), 0)
        self.assertEqual(core.held_repeats(250, 250, 40), 1)
        self.assertEqual(core.held_repeats(274, 250, 40), 1)
        self.assertEqual(core.held_repeats(275, 250, 40), 2)
        self.assertEqual(core.held_repeats(1250, 250, 40), 41)
        self.assertEqual(core.held_repeats(60000, 250, 40), 255)
        self.assertEqual(core.held_repeats(900, 0, 0), 0)

    def test_pause_below_cutoff_counts_as_active(self):
        events = stream(20, 200) + stream(20, 200, first_gap=900)
        r = core.summarize(events, self.s)
        self.assertEqual(r["bursts"], 1)
        self.s["pause_cutoff_ms"] = 800
        r2 = core.summarize(events, self.s)
        self.assertEqual(r2["bursts"], 2)
        self.assertGreater(r2["wpm"], r["wpm"])

    def test_peak_needs_full_window(self):
        events = stream(60, 100)
        self.assertIsNone(core.summarize(events, self.s)["peak"])
        events = stream(400, 100) + stream(400, 200, first_gap=5000)
        peak = core.summarize(events, self.s)["peak"]
        self.assertAlmostEqual(peak, 120, delta=0.5)

    def test_combine_weights_by_time_not_days(self):
        a = core.summarize(stream(21, 120), {**self.s, "min_burst_keys": 1})
        b = core.summarize(stream(1001, 200), self.s)
        c = core.combine([a, b])
        self.assertAlmostEqual(c["wpm"], (1020 * 12000) / (20 * 120 + 1000 * 200), places=6)
        self.assertLess(c["wpm"], 62)

    def test_live_uses_recent_window(self):
        events = stream(400, 300) + stream(400, 150, first_gap=5000)
        self.assertAlmostEqual(core.live(events, self.s), 80, delta=0.5)

    def test_live_none_until_two_seconds(self):
        self.assertIsNone(core.live(stream(12, 100), self.s))

    def test_clamp_settings(self):
        s = core.clamp_settings({"pause_cutoff_ms": 5, "min_burst_keys": "999", "ignore_apps": ["x"]})
        self.assertEqual(s["pause_cutoff_ms"], 500)
        self.assertEqual(s["min_burst_keys"], 50)
        top = core.clamp_settings({"pause_cutoff_ms": 9000, "end_trim_keys": 5, "live_window_s": 300})
        self.assertEqual((top["pause_cutoff_ms"], top["end_trim_keys"], top["live_window_s"]), (2000, 3, 60))
        self.assertTrue(set(core.SLIDERS) <= set(core.SETTINGS))
        self.assertEqual(s["ignore_apps"], ["x"])
        self.assertEqual(s["live_window_s"], 30)

    def test_encode_roundtrip(self):
        for gap, delta in ((0, 1), (0, -1), (170, 1), (None, -1), (10**9, 1), (250, -7), (None, -255)):
            g, d = core.decode(core.encode(gap, delta))
            self.assertEqual(d, delta)
            self.assertEqual(g, core.BREAK_MS if gap is None or gap > core.BREAK_MS else gap)


class ReaderBehaviour(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_DATA_HOME"] = self.tmp.name + "/data"
        os.environ["XDG_CONFIG_HOME"] = self.tmp.name + "/config"
        os.environ["XDG_STATE_HOME"] = self.tmp.name + "/state"
        spec = importlib.util.spec_from_file_location("wpm_reader", os.path.join(SCRIPTS, "wpm-reader.py"))
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)
        self.r = self.mod.Reader(print_mode=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_classify(self):
        c = self.mod.classify
        self.assertEqual(c(30, set()), "char")
        self.assertEqual(c(30, {42}), "char")
        self.assertEqual(c(30, {100}), "char")
        self.assertEqual(c(57, set()), "char")
        self.assertIsNone(c(46, {29}))
        self.assertIsNone(c(30, {125}))
        self.assertIsNone(c(103, set()))
        self.assertEqual(c(14, set()), "backspace")
        self.assertEqual(c(14, {29}), "backspace")
        self.assertIsNone(c(14, {125}))

    def feed(self, rows):
        """Push raw kernel input events (ms, code, value) through read_device."""
        rfd, wfd = os.pipe()
        os.set_blocking(rfd, False)
        os.write(wfd, b"".join(self.mod.EVENT.pack(ms // 1000, ms % 1000 * 1000, self.mod.EV_KEY, code, value)
                               for ms, code, value in rows))
        self.r.read_device("pipe", rfd)
        os.close(rfd)
        os.close(wfd)

    def test_held_key_counts_once(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 5000
        rows = [(now, 23, 1)] + [(now + 250 + 25 * i, 23, 2) for i in range(40)] + [(now + 1300, 23, 0)]
        self.feed(rows)
        self.assertEqual(len(self.r.today), 1)
        self.assertEqual(core.decode(self.r.today[0])[1], 1)

    def test_held_key_inside_a_word_adds_no_chars(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 9000
        rows = []
        for i in range(20):
            rows += [(now + 150 * i, 30 + i % 9, 1), (now + 150 * i + 60, 30 + i % 9, 0)]
        rows += [(now + 150 * 9 + 70 + 10 * i, 30, 2) for i in range(6)]
        rows.sort()
        self.feed(rows)
        r = core.summarize(self.r.today, self.r.settings)
        self.assertEqual(len(self.r.today), 20)
        self.assertEqual((r["chars"], r["active_ms"]), (19, 19 * 150))

    def type_keys(self, start, codes, step=150, held=()):
        """Rows for tapping `codes` one after another; `held` = modifier codes down throughout."""
        rows = [(start - 5, m, 1) for m in held]
        for i, code in enumerate(codes):
            rows += [(start + step * i, code, 1), (start + step * i + 60, code, 0)]
        end = start + step * len(codes)
        return rows + [(end - 50, m, 0) for m in held], end

    def deltas(self):
        return [core.decode(v)[1] for v in self.r.today]

    def test_ctrl_backspace_takes_the_word_back(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 9000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        rows, t = self.type_keys(now, [35, 18, 38, 38, 24, 57, 17, 24, 19])
        more, t = self.type_keys(t, [14], held=(29,))
        self.feed(rows + more)
        self.assertEqual(self.deltas(), [1] * 9 + [-3])
        more, t = self.type_keys(t, [14], held=(97,))
        self.feed(more)
        self.assertEqual(self.deltas()[-1], -6)
        more, t = self.type_keys(t, [14], held=(29,))
        self.feed(more)
        self.assertEqual(self.deltas()[-1], -1)

    def test_ctrl_backspace_after_backspaces_takes_what_is_left(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 9000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        rows, t = self.type_keys(now, [30, 31, 32, 33, 34, 14, 14])
        more, t = self.type_keys(t, [14], held=(29,))
        self.feed(rows + more)
        self.assertEqual(self.deltas(), [1] * 5 + [-1, -1, -3])

    def test_ctrl_backspace_is_one_letter_when_the_cursor_may_have_moved(self):
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        cases = {"arrow key": [105], "shortcut": None, "Enter": [28], "Tab": [15]}
        now = int(dt.datetime.now().timestamp() * 1000) - 60000
        for name, codes in cases.items():
            self.r.today = self.mod.array.array("i")
            rows, t = self.type_keys(now, [30, 31, 32, 33, 34])
            if codes is None:
                more, t = self.type_keys(t, [30], held=(29,))
            else:
                more, t = self.type_keys(t, codes)
            last, t = self.type_keys(t, [14], held=(29,))
            self.feed(rows + more + last)
            self.assertEqual(self.deltas()[-1], -1, name)
            now = t + 500
        self.r.today = self.mod.array.array("i")
        rows, t = self.type_keys(now, [30, 31, 32, 33, 34])
        last, t = self.type_keys(t + 11000, [14], held=(29,))
        self.feed(rows + last)
        self.assertEqual(self.deltas()[-1], -1, "long pause")
        self.r.today = self.mod.array.array("i")
        rows, t = self.type_keys(t + 500, [30, 31, 32, 33, 34])
        self.feed(rows)
        self.r.words.reset()
        last, t = self.type_keys(t, [14], held=(29,))
        self.feed(last)
        self.assertEqual(self.deltas()[-1], -1, "window switch")

    def test_shift_does_not_break_a_word(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 9000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        rows, t = self.type_keys(now, [30], held=(42,))
        more, t = self.type_keys(t, [31, 32, 33])
        last, t = self.type_keys(t, [14], held=(29,))
        self.feed(rows + more + last)
        self.assertEqual(self.deltas(), [1, 1, 1, 1, -4])

    def test_ctrl_backspace_costs_the_word_in_a_burst(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 20000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        rows, t = self.type_keys(now, ([30] * 5 + [57]) * 5 + [30] * 5)
        more, t = self.type_keys(t, [14], held=(29,))
        again, t = self.type_keys(t, [30] * 5 + [57])
        self.feed(rows + more + again)
        r = core.summarize(self.r.today, self.r.settings)
        self.assertEqual(r["chars"], 34 - 5 + 6)

    def test_held_ctrl_backspace_takes_a_word_per_repeat(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 20000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        rows, t = self.type_keys(now, ([30] * 4 + [57]) * 4)
        rows += [(t - 5, 29, 1), (t, 14, 1), (t + 290, 14, 0), (t + 300, 29, 0)]
        self.feed(rows)
        self.assertEqual(self.deltas()[-2:], [-5, -10])

    def test_tapped_backspace_takes_one_letter(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 5000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        self.feed([(now, 14, 1), (now + 90, 14, 0), (now + 200, 14, 1), (now + 290, 14, 0)])
        self.assertEqual([core.decode(v) for v in self.r.today], [(core.BREAK_MS, -1), (200, -1)])

    def test_held_backspace_takes_its_repeats_too(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 5000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        rows = [(now, 14, 1)] + [(now + 250 + 33 * i, 14, 2) for i in range(15)] + [(now + 750, 14, 0)]
        self.feed(rows)
        self.assertEqual([core.decode(v) for v in self.r.today], [(core.BREAK_MS, -1), (750, -21)])

    def test_held_backspace_costs_chars_and_time_in_a_burst(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 9000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        rows = [(now + 150 * i, 30, 1) for i in range(30)]
        t = now + 150 * 30
        rows += [(t, 14, 1), (t + 500, 14, 0)]
        rows += [(t + 600 + 150 * i, 30, 1) for i in range(12)]
        self.feed(rows)
        r = core.summarize(self.r.today, self.r.settings)
        self.assertEqual(r["chars"], 29 - 12 + 12)
        self.assertEqual(r["active_ms"], 150 * 30 + 500 + 100 + 150 * 11)

    def test_backspace_hold_is_dropped_when_another_key_came_between(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 5000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        self.feed([(now, 14, 1), (now + 100, 30, 1), (now + 900, 14, 0)])
        self.assertEqual([core.decode(v)[1] for v in self.r.today], [-1, 1])

    def test_backspace_released_while_paused_records_nothing(self):
        now = int(dt.datetime.now().timestamp() * 1000) - 5000
        self.r.repeat_delay_ms, self.r.repeat_rate = 250, 40
        self.feed([(now, 14, 1)])
        self.r.set_paused(True)
        self.feed([(now + 900, 14, 0)])
        self.assertEqual(len(self.r.today), 1)

    def test_midnight_splits_days(self):
        midnight = dt.datetime(2026, 11, 4, 0, 0, 0)
        start = int((midnight - dt.timedelta(seconds=2)).timestamp() * 1000)
        self.r.day = "2026-11-03"
        self.r.today = self.mod.array.array("i")
        for i in range(30):
            self.r.record(start + i * 150, True)
        self.assertEqual(self.r.day, "2026-11-04")
        self.assertIn("2026-11-03", self.r.day_cache)
        before = self.r.day_cache["2026-11-03"]["keys"]
        self.assertEqual(before + len(self.r.today), 30)
        self.assertEqual(core.decode(self.r.today[0])[0], core.BREAK_MS)

    def test_paused_and_ignored_record_nothing(self):
        self.r.set_paused(True)
        self.r.record(1_000_000, True)
        self.assertEqual(len(self.r.session), 0)
        self.r.set_paused(False)
        self.r.apply_settings({**self.r.settings, "ignore_apps": GAME_PATTERNS}, persist=False)
        self.r.app = "com.nvidia.geforcenow"
        self.r.update_ignored()
        self.r.record(1_000_100, True)
        self.assertEqual(len(self.r.session), 0)

    def test_ignore_matches_class_or_title(self):
        self.r.apply_settings({**self.r.settings, "ignore_apps": GAME_PATTERNS}, persist=False)
        self.r.app, self.r.title = "brave-browser", "Fortnite - GeForce NOW - Brave"
        self.r.update_ignored()
        self.assertTrue(self.r.ignored)
        self.r.app, self.r.title = "com.nvidia.geforcenow", "x"
        self.r.update_ignored()
        self.assertTrue(self.r.ignored)
        self.r.app, self.r.title = "brave-browser", "Gmail"
        self.r.update_ignored()
        self.assertFalse(self.r.ignored)

    def test_ignore_current_and_remove(self):
        self.r.app, self.r.title = "org.some.Game", "Level 1"
        self.r.command({"cmd": "ignore-current"})
        self.assertIn(r"org\.some\.Game", self.r.settings["ignore_apps"])
        self.assertTrue(self.r.ignored)
        self.r.command({"cmd": "defaults"})
        self.assertIn(r"org\.some\.Game", self.r.settings["ignore_apps"])
        self.r.command({"cmd": "ignore-remove", "pattern": r"org\.some\.Game"})
        self.assertFalse(self.r.ignored)

    def test_settings_change_recomputes_history(self):
        day = "2020-01-01"
        events = self.mod.array.array("i", stream(20, 200) + stream(20, 200, first_gap=900))
        self.mod.save_day(day, events)
        self.r.load_day_cache()
        one = self.r.day_cache[day]["bursts"]
        self.r.apply_settings({**self.r.settings, "pause_cutoff_ms": 800})
        self.assertEqual(one, 1)
        self.assertEqual(self.r.day_cache[day]["bursts"], 2)
        self.r.command({"cmd": "defaults"})
        self.assertEqual(self.r.settings, core.default_settings())
        self.assertEqual(self.r.day_cache[day]["bursts"], 1)

    def test_report_command_is_silent_when_the_page_cannot_be_written(self):
        self.mod.TEMPLATE_PATH = self.tmp.name + "/missing.html"
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.r.command({"cmd": "report"})
        self.assertNotIn('"type": "report"', out.getvalue())
        self.assertIn("report: ", err.getvalue())

    def run_loop(self, seconds, each_tick=None):
        clock = {"t": 1000.0}
        self.mod.time = types.SimpleNamespace(monotonic=lambda: clock["t"], time=time.time)
        self.r.rescan = self.r.connect_hypr = lambda: None
        flushes, real_flush = [], self.r.flush

        def flush():
            if self.r.dirty:
                flushes.append(clock["t"] - 1000)
            real_flush()

        def select(timeout=None):
            clock["t"] += 1
            if clock["t"] - 1000 > seconds:
                raise StopIteration
            if each_tick:
                each_tick()
            return []

        self.r.flush, self.r.sel.select = flush, select
        self.r.last_flush = 990.0
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(StopIteration):
            self.r.run()
        return flushes

    def test_typing_is_saved_soon_after_it_stops(self):
        now = int(time.time() * 1000)
        flushes = self.run_loop(8, lambda: self.r.record(now, 1) if not len(self.r.today) else None)
        self.assertEqual(flushes, [6.0])
        self.assertTrue(os.path.exists(self.mod.day_path(self.r.day)))

    def test_steady_typing_does_not_save_every_second(self):
        now = int(time.time() * 1000)
        flushes = self.run_loop(30, lambda: self.r.record(now + 1000 * len(self.r.today), 1))
        self.assertLessEqual(len(flushes), 3)

    def test_stdin_closed_saves_and_exits(self):
        rfd, wfd = os.pipe()
        os.close(wfd)
        self.r.sel.register(rfd, self.mod.selectors.EVENT_READ, ("stdin", None))
        self.r.record(int(time.time() * 1000), 1)
        with open(rfd, "rb") as stdin, unittest.mock.patch.object(sys, "stdin", stdin), \
                self.assertRaises(SystemExit) as done:
            self.r.read_stdin()
        self.assertEqual(done.exception.code, 0)
        self.assertTrue(os.path.exists(self.mod.day_path(self.r.day)))

    def test_unplugged_keyboard_does_not_leave_a_modifier_held(self):
        now = int(time.time() * 1000) - 9000
        rfd, wfd = os.pipe()
        os.set_blocking(rfd, False)
        self.r.devices["A"] = rfd
        self.r.sel.register(rfd, self.mod.selectors.EVENT_READ, ("dev", "A"))
        os.write(wfd, self.mod.EVENT.pack(now // 1000, now % 1000 * 1000, self.mod.EV_KEY, 29, 1))
        self.r.read_device("A", rfd)
        self.r.close_device("A")
        os.close(wfd)
        rows, _ = self.type_keys(now + 1000, [30] * 50)
        self.feed(rows)
        self.assertEqual(len(self.r.today), 50)

    def test_unreadable_settings_file_keeps_current_values(self):
        custom = {**core.default_settings(), "pause_cutoff_ms": 1500, "ignore_apps": ["steam"]}
        self.mod.save_settings(custom)
        self.r = self.mod.Reader(print_mode=True)
        with open(self.mod.SETTINGS_PATH, "w") as f:
            f.write('{"pause')
        os.utime(self.mod.SETTINGS_PATH, (1, 1))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.r.check_settings_file()
        self.assertEqual(self.r.settings, core.clamp_settings(custom))
        self.assertEqual(err.getvalue().count("\n"), 1)
        self.r.command({"cmd": "settings", "live_window_s": 40})
        self.assertEqual(self.mod.load_settings()["pause_cutoff_ms"], 1500)
        self.assertEqual(self.mod.load_settings()["ignore_apps"], ["steam"])

    def test_pause_survives_a_restart_until_resumed(self):
        self.r.set_paused(True)
        st = os.stat(self.mod.STATE_DIR)
        self.assertEqual(st.st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(self.mod.PAUSED_PATH).st_mode & 0o777, 0o600)
        again = self.mod.Reader(print_mode=True)
        self.assertTrue(again.paused)
        again.record(1_000_000, True)
        self.assertEqual(len(again.session), 0)
        again.set_paused(False)
        self.assertFalse(os.path.lexists(self.mod.PAUSED_PATH))
        self.assertFalse(self.mod.Reader(print_mode=True).paused)

    def broken_disk(self, *also):
        """Nothing can be written; with "unlink", nothing can be removed either."""
        stack = contextlib.ExitStack()
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        stack.enter_context(unittest.mock.patch.object(
            self.mod, "atomic_write", side_effect=OSError(errno.ENOSPC, "No space left on device")))
        for name in also:
            stack.enter_context(unittest.mock.patch.object(
                self.mod.os, name, side_effect=OSError(errno.EROFS, "Read-only file system")))
        return stack

    def restart(self):
        r = self.mod.Reader(print_mode=True)
        r.claim_counting()
        return r

    def test_first_start_counts_and_a_restart_keeps_counting(self):
        self.assertFalse(self.restart().paused)
        self.assertFalse(self.restart().paused)

    def test_pause_on_a_full_disk_survives_a_restart(self):
        r = self.restart()
        with self.broken_disk():
            r.set_paused(True)
        self.assertTrue(r.stats()["pause_saved"])
        self.assertTrue(self.restart().paused)

    def test_pause_that_cannot_be_saved_is_reported_and_retried(self):
        r = self.restart()
        with self.broken_disk("unlink"):
            r.set_paused(True)
            self.assertTrue(r.paused)
            self.assertFalse(r.stats()["pause_saved"])
            self.assertTrue(self.restart().paused)
        r.save_pause()
        self.assertTrue(r.stats()["pause_saved"])
        self.assertTrue(self.restart().paused)

    def test_typing_that_cannot_be_saved_is_kept_and_saved_later(self):
        r = self.restart()
        first, second = r.day, "2099-01-02"
        r.today.append(core.encode(None, 1))
        r.dirty = True
        with self.broken_disk():
            r.flush()
            self.assertTrue(r.dirty)
            r.command({"cmd": "settings", "live_window_s": 40})
            self.assertEqual(r.settings["live_window_s"], 40)
            r.roll_day(second)
        self.assertEqual(len(r.today), 0)
        r.flush()
        self.assertEqual(len(self.mod.load_day(first)), 1)
        self.assertEqual(r.unsaved_days, {})

    def test_resume_that_cannot_be_saved_starts_paused(self):
        r = self.restart()
        r.set_paused(True)
        with self.broken_disk("unlink"):
            r.set_paused(False)
        self.assertFalse(r.paused)
        self.assertFalse(r.stats()["pause_saved"])
        self.assertTrue(self.restart().paused)

    def test_missing_pause_state_means_paused_until_resumed(self):
        r = self.restart()
        os.unlink(self.mod.COUNTING_PATH)
        r = self.restart()
        self.assertTrue(r.paused)
        r.set_paused(False)
        self.assertFalse(self.restart().paused)

    def test_building_the_report_leaves_the_pause_state_alone(self):
        self.mod.Reader(print_mode=True).write_report()
        self.assertFalse(os.path.lexists(self.mod.STATE_DIR))

    def test_unreadable_pause_file_still_means_paused(self):
        self.mod.private_dir(self.mod.STATE_DIR)
        with open(self.mod.PAUSED_PATH, "wb") as f:
            f.write(b"\xff{garbage")
        self.assertTrue(self.mod.Reader(print_mode=True).paused)
        with unittest.mock.patch.object(self.mod.os, "lstat", side_effect=PermissionError):
            self.assertTrue(self.mod.load_paused())

    def test_cli_defaults_keeps_the_ignore_list(self):
        umask = os.umask(0o022)
        try:
            for argv in (["--set", "ignore_apps=steam,discord"], ["--defaults"]):
                with unittest.mock.patch.object(sys, "argv", ["wpm-reader.py"] + argv), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.mod.main()
        finally:
            os.umask(umask)
        self.assertEqual(self.mod.load_settings()["ignore_apps"], ["steam", "discord"])

    def test_repeat_rate_is_read_again_after_a_config_reload(self):
        def run(cmd, **kw):
            value = 400 if cmd[2] == "input:repeat_delay" else 40
            return types.SimpleNamespace(stdout='{"int": %d}' % value)
        a, b = socket.socketpair()
        a.setblocking(False)
        self.r.hypr = a
        b.sendall(b"configreloaded>>\n")
        with unittest.mock.patch.object(self.mod.subprocess, "run", run):
            self.r.read_hypr()
        a.close()
        b.close()
        self.assertEqual((self.r.repeat_delay_ms, self.r.repeat_rate), (400, 40))

    def test_live_is_not_recomputed_without_new_keys(self):
        now = int(time.time() * 1000) - 9000
        for i in range(40):
            self.r.record(now + 150 * i, 1)
        first = self.r.stats()["live"]
        with unittest.mock.patch.object(core, "live", side_effect=AssertionError):
            for _ in range(5):
                self.assertEqual(self.r.stats()["live"], first)
        self.assertIsNotNone(first)

    def test_ignore_says_whether_the_app_or_the_title_matched(self):
        self.r.apply_settings({**self.r.settings, "ignore_apps": GAME_PATTERNS}, persist=False)
        self.r.app, self.r.title = "chromium", "Fortnite on GeForce NOW"
        self.r.update_ignored()
        self.assertEqual((self.r.ignored, self.r.stats()["ignored_by"]), (True, "title"))
        self.r.app, self.r.title = "com.nvidia.geforcenow", "x"
        self.r.update_ignored()
        self.assertEqual((self.r.ignored, self.r.stats()["ignored_by"]), (True, "app"))
        self.r.app, self.r.title = "chromium", "Gmail"
        self.r.update_ignored()
        self.assertEqual((self.r.ignored, self.r.stats()["ignored_by"]), (False, ""))

    def test_week_is_sum_of_chars_over_time(self):
        for day, gap in (("2026-11-02", 200), ("2026-11-03", 100)):
            self.mod.save_day(day, self.mod.array.array("i", stream(101, gap)))
        self.r.day = "2026-11-04"
        self.r.today = self.mod.array.array("i")
        self.r.load_day_cache()
        st = self.r.stats()
        self.assertAlmostEqual(st["week"]["wpm"], 200 * 12000 / (100 * 200 + 100 * 100), delta=0.1)


    def test_report_reads_the_minimum_from_its_data(self):
        self.r.write_report()
        with open(self.mod.REPORT_PATH, encoding="utf-8") as f:
            page = f.read()
        self.assertIn('"min_ms":%d' % core.STAT_MIN_ACTIVE_MS, page)
        self.assertIn("const MIN_MS = DATA.min_ms;", page)

    def test_a_pipe_in_place_of_a_data_file_does_not_block(self):
        os.makedirs(self.mod.CONFIG_DIR, exist_ok=True)
        os.makedirs(self.mod.DAYS_DIR, exist_ok=True)
        for path in (self.mod.SETTINGS_PATH, self.mod.day_path("2026-01-02")):
            if os.path.exists(path):
                os.unlink(path)
            os.mkfifo(path)
        self.assertEqual(self.mod.load_settings(), self.mod.core.default_settings())
        self.assertEqual(len(self.mod.load_day("2026-01-02")), 0)

    def test_lock_down_leaves_the_target_of_a_link_alone(self):
        os.makedirs(self.mod.STATE_DIR, exist_ok=True)
        target = os.path.join(os.path.dirname(self.mod.STATE_DIR), "outside")
        with open(target, "w") as f:
            f.write("x")
        os.chmod(target, 0o644)
        link = os.path.join(self.mod.STATE_DIR, "link")
        os.symlink(target, link)
        self.mod.lock_down()
        self.assertEqual(os.stat(target).st_mode & 0o777, 0o644)

    def test_the_report_escapes_every_angle_bracket(self):
        r = self.mod.Reader(print_mode=True)
        r.settings["ignore_apps"] = ["<!--<script>"]
        self.assertTrue(r.write_report())
        with open(self.mod.REPORT_PATH, encoding="utf-8") as f:
            self.assertNotIn("<!--<script>", f.read())


if __name__ == "__main__":
    unittest.main()
