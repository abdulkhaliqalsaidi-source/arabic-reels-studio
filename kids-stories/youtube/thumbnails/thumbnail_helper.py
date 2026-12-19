"""YouTube 1280x720 Kids Thumbnail Generator Wrapper."""
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'renderer'))


def export_thumbnail(story_path, out_dir=None):
    from render import render_story
    return render_story(story_path, fmt='thumbnail', voice_provider='none', still_sec=0.0, out_dir=out_dir)
