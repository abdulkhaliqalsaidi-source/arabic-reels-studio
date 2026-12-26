import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))

import render as R  # noqa: E402


class TestAdPosterStudio(unittest.TestCase):
    def test_arabic_shaping_and_tokens(self):
        self.assertTrue(R.has_arabic('خصم 25%'))
        toks = R.parse_tokens('مذاق ^البن^ *الأصيل*')
        self.assertEqual(len(toks), 4)

    def test_service_card_all_sizes(self):
        ad = R.load_spec(os.path.join(ROOT, 'examples', 'dev-services-ad-ar.json'))
        for sz, dims in R.SIZES.items():
            im = R.render_poster(ad, sz)
            self.assertEqual(im.size, dims)

    def test_every_example_loads_and_renders(self):
        examples = os.path.join(ROOT, 'examples')
        for filename in sorted(os.listdir(examples)):
            if not filename.endswith('.json'):
                continue
            with self.subTest(example=filename):
                ad = R.load_spec(os.path.join(examples, filename))
                image = R.render_poster(ad, 'square')
                self.assertEqual(image.size, (1080, 1080))

    def test_all_themes_and_layouts_without_image(self):
        ad = R.load_spec(os.path.join(ROOT, 'examples', 'dev-services-ad-ar.json'))
        for layout in ('luxury_dark', 'hero_product', 'flash_sale', 'split_promo', 'service_card'):
            for th in ('dark_gold', 'emerald', 'crimson', 'navy', 'paper'):
                test_ad = dict(ad, layout=layout, theme=th, badge='خصم 30%', price='99 ريال', old_price='140 ريال')
                im = R.render_poster(test_ad, 'square')
                self.assertEqual(im.size, (1080, 1080))

    def test_motion_ad_exports_real_mp4_through_shared_timeline(self):
        from allskill_core.quality import ffmpeg_path
        if not ffmpeg_path():
            self.skipTest('FFmpeg/imageio-ffmpeg is unavailable')
        ad = R.load_spec(os.path.join(ROOT, 'examples', 'dev-services-ad-ar.json'))
        with tempfile.TemporaryDirectory() as temp:
            output = os.path.join(temp, 'motion-ad.mp4')
            result = R.render_video_ad(ad, 'square', duration=1, output_path=output,
                                       motion='slow_push_in')
            self.assertTrue(Path(output).is_file())
            self.assertIn('decode', {check.name for check in result.quality.checks})
            self.assertEqual(result.quality.metadata['width'], 1080)
            self.assertEqual(result.quality.metadata['height'], 1080)


if __name__ == '__main__':
    unittest.main()
