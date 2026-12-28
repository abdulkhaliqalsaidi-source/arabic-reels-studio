import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))

import map_draw as D  # noqa: E402
import render as R  # noqa: E402
import sfx  # noqa: E402
import voice  # noqa: E402


class TestMapDocsEngine(unittest.TestCase):
    def test_mercator_and_geojson(self):
        wm = D.WorldMap()
        self.assertGreater(len(wm.countries), 150)
        codes = {c['code'] for c in wm.countries}
        for need in ('YEM', 'DJI', 'EGY', 'SAU'):
            self.assertIn(need, codes)

    def test_sfx_and_voice(self):
        for name in ('whoosh', 'radar', 'boom', 'tick', 'typewriter', 'pop', 'sparkle'):
            self.assertIsNotNone(sfx.get(name))
        self.assertEqual(voice.clean_arabic_tts('أكثر من 12% كاش اليوم.'), 'أكثر من 12 بالمئة نقداً اليوم.')
        v = voice.voice_for('elevenlabs', {'elevenlabs': 'george'}, 0, lang='ar')
        self.assertEqual(v['id'], 'JBFqnCBsd6RMkjVDRZzb')

    def test_render_all_themes_and_endcard(self):
        path = os.path.join(ROOT, 'examples', 'bab-el-mandeb-ar.json')
        for th in ('dark_geo', 'vox', 'vintage', 'satellite'):
            st = R.load(path, voice_override='none', theme_override=th)
            R.timeline(st)
            r = R.Renderer(st)
            frame = r.frame(6.0)
            self.assertEqual(frame.size, (D.W, D.H))
            if th == 'satellite':
                # Verify real offline NASA Blue Marble raster exists and drives non-flat satellite base
                self.assertTrue(os.path.exists(D.SAT_DATA))
                base_sat, *_ = r.world.render_base(43.3, 12.6, 8.0, theme='satellite')
                base_dark, *_ = r.world.render_base(43.3, 12.6, 8.0, theme='dark_geo')
                self.assertNotEqual(base_sat.tobytes()[:4000], base_dark.tobytes()[:4000])
            self.assertEqual(r.frame(st['_end_beats'] + 0.6).size, (D.W, D.H))
            self.assertGreater(len(r.audio()), 0)

    def test_every_example_loads_and_renders_a_frame(self):
        examples = os.path.join(ROOT, 'examples')
        for filename in sorted(os.listdir(examples)):
            if not filename.endswith('.json'):
                continue
            with self.subTest(example=filename):
                st = R.load(os.path.join(examples, filename), voice_override='none')
                R.timeline(st)
                renderer = R.Renderer(st)
                self.assertEqual(renderer.frame(0.7).size, (D.W, D.H))


if __name__ == '__main__':
    unittest.main()
