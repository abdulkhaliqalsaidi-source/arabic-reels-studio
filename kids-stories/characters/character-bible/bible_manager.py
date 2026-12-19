"""Character Identity System & Character Bible Manager for kids-stories."""
import copy
import json
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, SKILL_ROOT)
from schemas.validator import validate_file  # noqa: E402

BIBLE_PATH = os.path.join(SKILL_ROOT, 'characters', 'character-bible', 'bible.json')
CHAR_SCHEMA = os.path.join(SKILL_ROOT, 'schemas', 'character-bible.schema.json')


def _sync_individual_character_files(bible):
    """Persist per-character JSON & canonical SVG reference docs under characters/<species>/."""
    species_dir_map = {
        'child': 'child',
        'girl': 'girl',
        'grandparents': 'grandparents',
        'rabbit': 'rabbit',
        'cat': 'cat',
        'owl': 'owl',
    }
    for cid, c in bible.get('characters', {}).items():
        sp_dir = os.path.join(SKILL_ROOT, 'characters', species_dir_map[c['species']])
        os.makedirs(sp_dir, exist_ok=True)
        with open(os.path.join(sp_dir, f'{cid}.bible.json'), 'w', encoding='utf8') as fh:
            json.dump(c, fh, ensure_ascii=False, indent=2)

        svg_path = os.path.join(SKILL_ROOT, c['svg_ref'])
        if not os.path.exists(svg_path):
            p = c['palette']
            svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 300">
  <title>{c['name_ar']} ({c['id']}) - Character Bible Canonical Ref</title>
  <rect width="240" height="300" rx="28" fill="#FAF8F4"/>
  <ellipse cx="120" cy="272" rx="56" ry="12" fill="#00000018"/>
  <rect x="78" y="148" width="84" height="86" rx="26" fill="{p['primary']}" stroke="{p['outline']}" stroke-width="5"/>
  <circle cx="120" cy="102" r="52" fill="{p['skin_or_fur']}" stroke="{p['outline']}" stroke-width="5"/>
  <circle cx="96" cy="112" r="9" fill="{p['cheeks']}" opacity="0.65"/>
  <circle cx="144" cy="112" r="9" fill="{p['cheeks']}" opacity="0.65"/>
  <circle cx="102" cy="96" r="7" fill="{p['outline']}"/>
  <circle cx="138" cy="96" r="7" fill="{p['outline']}"/>
  <path d="M 108 118 Q 120 130 132 118" fill="none" stroke="{p['outline']}" stroke-width="4" stroke-linecap="round"/>
  <circle cx="120" cy="186" r="12" fill="{p['secondary']}"/>
</svg>\n'''
            with open(svg_path, 'w', encoding='utf8') as sfh:
                sfh.write(svg)


def load_bible():
    with open(BIBLE_PATH, encoding='utf8') as fh:
        bible = json.load(fh)
    _sync_individual_character_files(bible)
    return bible


def validate_bible(bible=None):
    bible = bible or load_bible()
    errors = []
    seen_voices = {}
    for cid, c in bible.get('characters', {}).items():
        errs = validate_file(c, CHAR_SCHEMA)
        errors.extend([f'{cid}: {e}' for e in errs])
        svg_abs = os.path.join(SKILL_ROOT, c.get('svg_ref', ''))
        if not os.path.exists(svg_abs):
            errors.append(f'{cid}: missing canonical SVG reference {c.get("svg_ref")}')
        preset = (c.get('voice') or {}).get('preset')
        if preset in seen_voices:
            errors.append(f'{cid}: voice preset {preset!r} collides with {seen_voices[preset]!r}')
        seen_voices[preset] = cid
    return errors


def verify_story_cast_identity(story, bible=None):
    """Verify every speaker & cast member in a story strictly matches Character Bible & allowed actions/emotions."""
    bible = bible or load_bible()
    chars = bible.get('characters', {})
    issues = []
    for cid in story.get('cast_bible_ids', []):
        if cid not in chars:
            issues.append(f'Unknown character id in cast_bible_ids: {cid!r}')
    for sc in story.get('scenes', []):
        sp = sc.get('speaker')
        if sp not in chars:
            issues.append(f"{sc['id']}: speaker {sp!r} is not defined in Character Bible.")
        for member in sc.get('cast', []):
            mid = member.get('id')
            if mid not in chars:
                issues.append(f"{sc['id']}: cast character {mid!r} missing from Character Bible.")
                continue
            cdef = chars[mid]
            if member.get('emotion') not in cdef['allowed_emotions']:
                issues.append(f"{sc['id']}: invalid emotion {member.get('emotion')!r} for {mid}.")
            if member.get('action') not in cdef['allowed_actions']:
                issues.append(f"{sc['id']}: invalid action {member.get('action')!r} for {mid}.")
            # Reject any runtime palette/outfit override attempts in scene cast entries
            for forbidden_override in ('palette', 'color', 'outfit', 'skin_or_fur', 'voice'):
                if forbidden_override in member:
                    issues.append(f"{sc['id']}: {mid} attempted identity drift override ({forbidden_override}); blocked by Character Identity System.")
    return issues


def evolve_character(char_id, badge=None, lesson=None, save=False):
    """Safely evolve character traits across episodes (badges & lessons only; visual identity stays locked)."""
    bible = load_bible()
    chars = bible['characters']
    if char_id not in chars:
        raise KeyError(f'Unknown character {char_id!r}')
    c = copy.deepcopy(chars[char_id])
    ev = c.setdefault('evolution', {'locked_visual_identity': True, 'current_badges': [], 'earned_lessons': []})
    if not ev.get('locked_visual_identity', True):
        raise ValueError(f'{char_id}: locked_visual_identity must stay true.')
    if badge and badge not in ev['current_badges']:
        allowed = (c.get('outfit') or {}).get('accessories_unlockable', [])
        if badge not in allowed:
            raise ValueError(f'{char_id}: badge {badge!r} not in unlockable accessories {allowed}.')
        ev['current_badges'].append(badge)
    if lesson and lesson not in ev['earned_lessons']:
        ev['earned_lessons'].append(lesson)
    chars[char_id] = c
    if save:
        with open(BIBLE_PATH, 'w', encoding='utf8') as fh:
            json.dump(bible, fh, ensure_ascii=False, indent=2)
        _sync_individual_character_files(bible)
    return c
