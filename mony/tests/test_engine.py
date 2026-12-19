import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))

import draw as D  # noqa: E402
import render as R  # noqa: E402
import sfx  # noqa: E402
import voice  # noqa: E402


class TestMoneyReelsEngine(unittest.TestCase):
    def test_arabic_detection_and_shaping(self):
        self.assertTrue(D.has_arabic('نفس الراتب'))
        self.assertFalse(D.has_arabic('SAME PAY'))
        shaped = D.shape_text('الادخار مقابل الإنفاق', rtl=True)
        self.assertTrue(len(shaped) > 0)

    def test_fonts_load(self):
        for fam in ('cairo', 'tajawal'):
            f = D.font('black', 48, arabic=True, family=fam)
            self.assertIsNotNone(f)
        for style in ('black', 'bold', 'italic', 'mono'):
            self.assertIsNotNone(D.font(style, 40, arabic=False))

    def test_sfx_library(self):
        for name in ('coin', 'cash', 'whoosh', 'pop', 'sparkle', 'thunder', 'sad', 'rise', 'tick', 'notify', 'cashier', 'clock'):
            arr = sfx.get(name)
            self.assertIsNotNone(arr, f'Missing SFX: {name}')
            self.assertGreater(len(arr), 0)

    def test_voice_defaults_and_overrides(self):
        v_ar = voice.voice_for('free', {}, 0, lang='ar')
        self.assertTrue(v_ar['id'].startswith('ar-'))
        v_beat = voice.voice_for('free', {'voice': {'speed': 1.0}}, 0, lang='ar', beat={'speed': 1.15, 'rate': '+5%'})
        self.assertAlmostEqual(v_beat['speed'], 1.15)
        self.assertEqual(v_beat['rate'], '+5%')

    def test_all_examples_load_and_render_frame(self):
        ex_dir = os.path.join(ROOT, 'examples')
        for fn in os.listdir(ex_dir):
            if not fn.endswith('.json'):
                continue
            st = R.load(os.path.join(ex_dir, fn), voice_override='none')
            R.timeline(st)
            r = R.Renderer(st)
            im = r.frame(1.0)
            self.assertEqual(im.size, (D.W, D.H))
            if st.get('_card', 0) > 0:
                ec = r.frame(st['_end_beats'] + 0.5)
                self.assertEqual(ec.size, (D.W, D.H))

    def test_phase2_props_camera_and_karaoke(self):
        st = {
            '_dir': ROOT,
            'lang': 'ar',
            'font': 'cairo',
            'stage': 'street',
            'music': 'calm',
            'voice': 'none',
            'captions': True,
            'karaoke': True,
            'handle': 'Abdulkhaliq Ali Al-Saidi',
            'endcard': True,
            'beats': [{
                'dur': 3.0,
                'title': ['*بطاقة* مقابل ^نمو^'],
                'say': 'اختبار العناصر الجديدة والكاميرا.',
                'cam': {'zoom': 1.1, 'focus': 'center', 'push': 0.03, 'shake': True},
                'lights': {'lamp': 1, 'moon': 0.5},
                'left': {'pose': 'sad', 'expr': 'shock', 'props': {'card': 'debt', 'chart': -0.8, 'wallet': 0.1}},
                'right': {'pose': 'cheer', 'expr': 'happy', 'props': {'hourglass': 1, 'chart': 0.9, 'wallet': 0.9}},
            }],
        }
        import json, tempfile
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf8') as tf:
            json.dump(st, tf, ensure_ascii=False)
            tmp = tf.name
        try:
            loaded = R.load(tmp, voice_override='none')
            R.timeline(loaded)
            r = R.Renderer(loaded)
            im = r.frame(0.4)
            self.assertEqual(im.size, (D.W, D.H))
            aud = r.audio()
            self.assertGreater(len(aud), 0)
        finally:
            os.remove(tmp)


    def test_themes_and_new_stages(self):
        import json, tempfile
        combos = [('paper', 'office', '3'), ('blueprint', 'bank', '1'), ('emerald', 'split', '')]
        for th, stg, bdg in combos:
            st = {
                'lang': 'ar', 'theme': th, 'stage': stg, 'voice': 'none', 'captions': True, 'karaoke': True,
                'beats': [{
                    'dur': 2.5, 'title': ['*اختبار* ^النمط^'], 'badge': bdg,
                    'say': 'اختبار الثيم الجديد والمسرح الجديد.', 'say_y': 1480,
                    'left': {'pose': 'think', 'expr': 'worried', 'sign': 'خطأ'},
                    'right': {'pose': 'cheer', 'expr': 'happy', 'sign': 'صح', 'props': {'chart': 0.8}},
                }],
            }
            with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf8') as tf:
                json.dump(st, tf, ensure_ascii=False)
                tmp = tf.name
            try:
                loaded = R.load(tmp, voice_override='none')
                R.timeline(loaded)
                r = R.Renderer(loaded)
                self.assertEqual(r.frame(1.0).size, (D.W, D.H))
            finally:
                os.remove(tmp)


if __name__ == '__main__':
    unittest.main()
