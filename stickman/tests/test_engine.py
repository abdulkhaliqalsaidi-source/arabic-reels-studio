import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))

import draw as D  # noqa: E402
import render as R  # noqa: E402
import voice  # noqa: E402


class TestStickmanComedyEngine(unittest.TestCase):
    def test_arabic_tts_cleaner_and_presets(self):
        self.assertEqual(voice.clean_arabic_tts('أريد كاش الآن.'), 'أريد نقداً الآن.')
        v_g = voice.voice_for('elevenlabs', {'voice': {'elevenlabs': 'george'}}, 0, lang='ar')
        self.assertEqual(v_g['id'], 'JBFqnCBsd6RMkjVDRZzb')
        v_ar = voice.voice_for('free', {}, 0, lang='ar')
        self.assertTrue(v_ar['id'].startswith('ar-'))

    def test_all_examples_and_pro_endcard(self):
        for folder in ('examples', 'skits'):
            ex_dir = os.path.join(ROOT, folder)
            for fn in os.listdir(ex_dir):
                if not fn.endswith('.json'):
                    continue
                with self.subTest(folder=folder, filename=fn):
                    sk = R.load(os.path.join(ex_dir, fn), voice_override='none')
                    R.build_audio(sk)
                    r = R.Renderer(sk, 15)
                    im = r.frame(1.0)
                    self.assertEqual(im.size, (D.W, D.H))
                    if sk.get('_card', 0) > 0:
                        ec = r.frame(sk['_end_lines'] + 0.6)
                        self.assertEqual(ec.size, (D.W, D.H))
                    for character in sk['cast'].values():
                        if character.get('color'):
                            self.assertEqual(character.get('shirt'), character['color'])
                    for line in sk['lines']:
                        if line.get('pose'):
                            self.assertIn(line['pose'], D.POSES)
                        for reaction in line.get('react', {}).values() if isinstance(line.get('react'), dict) else []:
                            if isinstance(reaction, dict) and reaction.get('pose'):
                                self.assertIn(reaction['pose'], D.POSES)


if __name__ == '__main__':
    unittest.main()
