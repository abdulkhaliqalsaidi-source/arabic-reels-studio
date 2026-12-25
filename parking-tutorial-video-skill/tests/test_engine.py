import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))

import park as P  # noqa: E402
import render as R  # noqa: E402
import sfx  # noqa: E402
import voice  # noqa: E402
from allskill_core.scene_adapters import parking_to_scene_project  # noqa: E402


class TestParkingTutorialEngine(unittest.TestCase):
    def test_arabic_voice_presets_and_cleaner(self):
        v_ar = voice.voice_for('free', {}, 0, lang='ar')
        self.assertTrue(v_ar['id'].startswith('ar-'))
        v_g = voice.voice_for('elevenlabs', {'voice': {'elevenlabs': 'george'}}, 0, lang='ar')
        self.assertEqual(v_g['id'], 'JBFqnCBsd6RMkjVDRZzb')
        self.assertIn('مقود', voice.clean_arabic_tts('لف دركسون لليمين'))
        self.assertIn('نقداً', voice.clean_arabic_tts('الدفع كاش الآن'))

    def test_sfx_library(self):
        for name in ('pop', 'whoosh', 'boom', 'ding', 'tick', 'buzz', 'beep', 'rewind'):
            arr = sfx.get(name)
            self.assertIsNotNone(arr, f'Missing SFX: {name}')
            self.assertGreater(len(arr), 0)

    def test_collision_free_plans_and_mistake_detection(self):
        for method in ('reverse_bay', 'forward_bay'):
            for slot in range(7):
                plan = P.plan_bay(method, slot, error=0.0)
                boxes = P.obstacles(plan)
                poses = P.sample_path(plan, step=8.0)
                self.assertFalse(any(P.hits(a, h, boxes) for _, a, h in poses),
                                 f'{method} slot {slot} collided on correct path')
        par = P.plan_parallel(error=0.0)
        self.assertFalse(any(P.hits(a, h, P.obstacles(par)) for _, a, h in P.sample_path(par, step=8.0)))

        # Mistake demo on middle bay should hit an adjacent car.
        wrong = P.plan_bay('reverse_bay', 3, error=R.ERRORS[('reverse_bay', 'early')])
        boxes = P.obstacles(wrong)
        crashed = any(P.hits(a, h, boxes) for i, a, h in P.sample_path(wrong, step=6.0) if i > 0)
        self.assertTrue(crashed)

    def test_all_arabic_and_legacy_english_examples_render(self):
        ex_dir = os.path.join(ROOT, 'examples')
        files = sorted(fn for fn in os.listdir(ex_dir) if fn.endswith('.json'))
        self.assertGreaterEqual(len(files), 6)
        for fn in files:
            with self.subTest(example=fn):
                cfg = R.load_lesson(os.path.join(ex_dir, fn), voice_override='none')
                plan, ph, total = R.build(cfg, ex_dir)
                r = R.Renderer(cfg, plan, ph, total)
                self.assertEqual(r.frame(1.0).size, (P.W, P.H))
                # Verify Arabic vs English detection preserves legacy English examples.
                if fn.endswith('-ar.json'):
                    self.assertTrue(cfg['_ar'])
                    self.assertEqual(ph[0]['pill'], 'نصيحة ركن')
                else:
                    self.assertFalse(cfg['_ar'])
                # Verify endcard renders cleanly when enabled.
                if ph[-1]['kind'] == 'card':
                    self.assertEqual(r.frame(ph[-1]['t0'] + 0.5).size, (P.W, P.H))
                aud = R.mix(cfg, ph, total)
                self.assertGreater(len(aud), 0)

    def test_scene_timeline_adapter(self):
        from PIL import Image
        cfg = R.load_lesson(os.path.join(ROOT, 'examples', 'reverse-bay-ar.json'), voice_override='none')
        plan, ph, _ = R.build(cfg, os.path.join(ROOT, 'examples'))
        with tempfile.TemporaryDirectory() as tmp:
            scene_assets = {}
            for idx in range(len(ph)):
                p = Path(tmp) / f'p-{idx}.png'
                Image.new('RGB', (270, 480), '#3b3c41').save(p)
                scene_assets[idx] = str(p)
            project, assets = parking_to_scene_project(cfg, ph, scene_assets, width=270, height=480, fps=10)
            self.assertEqual(project.metadata['skill'], 'parking-tutorial')
            self.assertEqual(project.metadata['adapter'], 'scene-level-v1')
            self.assertEqual(len(project.tracks[0].clips), len(ph))
            self.assertEqual(len(assets), len(ph))


if __name__ == '__main__':
    unittest.main()
