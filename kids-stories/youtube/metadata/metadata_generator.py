"""YouTube Kids Metadata Wrapper exporting build_youtube_metadata."""
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'youtube', 'publishing-checklist'))
from checklist_generator import build_youtube_metadata  # noqa: E402

__all__ = ['build_youtube_metadata']
