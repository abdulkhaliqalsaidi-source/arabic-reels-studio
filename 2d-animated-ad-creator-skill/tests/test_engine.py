import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))

import planner  # noqa: E402
import render as R  # noqa: E402
from allskill_core.io import load_json  # noqa: E402
from allskill_core.quality import ffmpeg_path  # noqa: E402
from allskill_core.rendering import TimelineRenderer  # noqa: E402
from allskill_core.scene_adapters import animated_ad_2d_to_scene_project  # noqa: E402
from allskill_core.visual_bible import VisualBible  # noqa: E402


class TestAnimatedAd2DEngine(unittest.TestCase):
    def test_10_part_arabic_pack_consistency_and_timings(self):
        for fn in ('yemeni-coffee-2d-ar.json', 'study-app-2d-ar.json'):
            with self.subTest(example=fn):
                spec = load_json(os.path.join(ROOT, 'examples', fn))
                pack = planner.build_production_pack(spec)
                self.assertEqual(pack['skill'], 'animated-ad-2d')
                self.assertEqual(len(pack['part_3_hook_options_ar']), 5)
                self.assertEqual(len(pack['part_10_edit_plan_ar']['variations_ar']), 3)
                # No overlapping timestamps and total matches requested duration.
                prev_end = 0.0
                for sc in pack['scenes']:
                    self.assertAlmostEqual(sc['start'], prev_end, places=3)
                    self.assertGreater(sc['end'], sc['start'])
                    self.assertTrue(sc['image_prompt_en'].startswith(pack['style_line_en']))
                    self.assertTrue(sc['video_prompt_en'].startswith(pack['style_line_en']))
                    self.assertIn('No text, no Arabic lettering', sc['image_prompt_en'])
                    prev_end = sc['end']
                self.assertAlmostEqual(prev_end, float(spec['duration']), places=3)
                bible = VisualBible.from_dict(pack['visual_bible'])
                self.assertEqual(bible.validate(), [])
                md = planner.format_production_pack_md(pack)
                self.assertIn('## 1. زاوية البيع الأساسية', md)
                self.assertIn('## 10. خطة المونتاج', md)

    def test_gender_aware_arabic_hook_copy(self):
        coffee = load_json(os.path.join(ROOT, 'examples', 'yemeni-coffee-2d-ar.json'))
        coffee_pack = planner.build_production_pack(coffee)
        self.assertIn('هذا سالم…', coffee_pack['part_4_chosen_hook_ar']['hook'])
        self.assertIn('يعيش', coffee_pack['part_4_chosen_hook_ar']['hook'])

        study = load_json(os.path.join(ROOT, 'examples', 'study-app-2d-ar.json'))
        study_pack = planner.build_production_pack(study)
        self.assertIn('هذه ليلى…', study_pack['part_4_chosen_hook_ar']['hook'])
        self.assertIn('تعيش', study_pack['part_4_chosen_hook_ar']['hook'])

        inferred = dict(study)
        inferred['character'] = {k: v for k, v in study['character'].items() if k != 'gender'}
        inferred_pack = planner.build_production_pack(inferred)
        self.assertIn('هذه ليلى…', inferred_pack['part_4_chosen_hook_ar']['hook'])

    def test_rack_focus_has_no_black_border_strip(self):
        if not ffmpeg_path():
            self.skipTest('FFmpeg is unavailable')
        import subprocess
        import numpy as np
        from PIL import Image
        from allskill_core.timeline import CameraMove, Clip, Project, Track, TrackKind, TransitionKind

        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / 'solid.png'
            Image.new('RGB', (270, 480), (140, 100, 60)).save(img_path)
            proj = Project(
                name='rack-focus-border',
                width=270,
                height=480,
                fps=15,
                tracks=[Track(
                    id='v',
                    kind=TrackKind.IMAGE,
                    name='v',
                    clips=[Clip(
                        id='c0',
                        asset_id='a0',
                        start=0.0,
                        duration=2.0,
                        width=270,
                        height=480,
                        camera_move=CameraMove.RACK_FOCUS,
                        transition_in=TransitionKind.FOCUS,
                        metadata={'media_type': 'image', 'fit_mode': 'cover'},
                    )],
                )],
            )
            out_mp4 = Path(tmp) / 'out.mp4'
            TimelineRenderer().render(proj, {'a0': str(img_path)}, str(out_mp4))
            raw = subprocess.check_output([
                ffmpeg_path(), '-loglevel', 'error', '-ss', '1.6', '-i', str(out_mp4),
                '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-',
            ])
            arr = np.frombuffer(raw, dtype=np.uint8).reshape(480, 270, 3)
            self.assertGreater(arr[-1].mean(), 40.0)
            self.assertGreater(arr[:, -1].mean(), 40.0)

    def test_both_styles_and_endcard_render(self):
        for fn in ('yemeni-coffee-2d-ar.json', 'study-app-2d-ar.json'):
            with self.subTest(example=fn):
                spec = R.load_spec(os.path.join(ROOT, 'examples', fn))
                pack = planner.build_production_pack(spec)
                im = R.render_storyboard_plate(spec, pack, pack['scenes'][0], 540, 960, include_text=True)
                self.assertEqual(im.size, (540, 960))
                ec = R.render_endcard(spec, pack, 540, 960)
                self.assertEqual(ec.size, (540, 960))

    def test_scene_timeline_exports_mp4_and_pack_files(self):
        if not ffmpeg_path():
            self.skipTest('FFmpeg is unavailable')
        spec = R.load_spec(os.path.join(ROOT, 'examples', 'study-app-2d-ar.json'))
        spec['duration'] = 15
        pack = planner.build_production_pack(spec)
        # Keep render fast by shortening clip durations inside a copy.
        for idx, sc in enumerate(pack['scenes']):
            sc['start'] = idx * 0.5
            sc['end'] = (idx + 1) * 0.5
        pack['endcard_duration'] = 0.5
        with tempfile.TemporaryDirectory() as tmp:
            R.write_pack_files(tmp, pack)
            for name in ('production-pack.json', 'production-pack.md', 'visual-bible.json', 'subtitles.srt', 'subtitles.vtt'):
                self.assertTrue((Path(tmp) / name).is_file())
            scene_assets = {}
            for idx, sc in enumerate(pack['scenes']):
                p = Path(tmp) / f'scene-{idx:02d}.png'
                R.render_storyboard_plate(spec, pack, sc, 270, 480, include_text=False).save(p)
                scene_assets[idx] = str(p)
            ec_path = Path(tmp) / 'endcard.png'
            R.render_endcard(spec, pack, 270, 480).save(ec_path)
            project, assets = animated_ad_2d_to_scene_project(
                pack, scene_assets, endcard_asset=str(ec_path), profile_name='9:16',
                width=270, height=480, fps=10,
            )
            res = TimelineRenderer().render(project, assets, str(Path(tmp) / 'ad2d.mp4'))
            self.assertTrue(Path(res.path).is_file())
            self.assertEqual(res.quality.metadata['width'], 270)
            self.assertEqual(res.quality.metadata['height'], 480)


if __name__ == '__main__':
    unittest.main()
