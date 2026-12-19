"""Programmatic Child Safety, Narrative Arc, Age Profile & Diacritics Validator."""
import json
import os
import re
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, SKILL_ROOT)
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'audio'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'subtitles'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'characters', 'character-bible'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'series-manager'))

from schemas.validator import validate_file  # noqa: E402
import voice as V  # noqa: E402
from subtitles import check_subtitle_safety  # noqa: E402
from bible_manager import verify_story_cast_identity  # noqa: E402
from series_manager import check_episode_continuity  # noqa: E402

STORY_SCHEMA = os.path.join(SKILL_ROOT, 'schemas', 'story.schema.json')
QUALITY_RULES_PATH = os.path.join(SKILL_ROOT, 'config', 'quality_rules.json')
AGE_PROFILES_PATH = os.path.join(SKILL_ROOT, 'config', 'age_profiles.json')


def validate_story(story):
    with open(QUALITY_RULES_PATH, encoding='utf8') as fh:
        rules = json.load(fh)
    with open(AGE_PROFILES_PATH, encoding='utf8') as fh:
        profiles = json.load(fh)

    errors = validate_file(story, STORY_SCHEMA)
    if errors:
        return errors

    age_profile = profiles[story['age_group']]
    scenes = story['scenes']
    mode = story.get('mode', 'story')

    # 1. Child safety & forbidden words/themes
    safety = rules['child_safety']
    all_text = story.get('title', '') + ' ' + story.get('moral', '') + ' ' + ' '.join(
        s.get('text', '') + ' ' + s.get('tts_text', '') for s in scenes
    )
    for term in safety['forbidden_themes']:
        if re.search(r'(?<!لا\s)(?<!بدون\s)\b' + re.escape(term) + r'\b', all_text):
            errors.append(f'Child safety violation: forbidden theme {term!r} found.')
    for pat in safety['forbidden_behaviors_regex']:
        if re.search(pat, all_text):
            errors.append(f'Child safety behavior violation matched regex {pat!r}.')

    # 2. Narrative completeness (5 acts for stories; educational acts for edu)
    acts_present = [s['act'] for s in scenes]
    if mode == 'story':
        for req_act in rules['narrative']['required_acts']:
            if req_act not in acts_present:
                errors.append(f'Narrative completeness: missing required act {req_act!r}.')
    else:
        for req_act in ('edu_intro', 'edu_item', 'edu_recap'):
            if req_act not in acts_present:
                errors.append(f'Educational completeness: missing required act {req_act!r}.')

    # 3. Loanwords & Mandatory Diacritics check on tts_text
    min_ratio = float(rules['narrative']['min_diacritics_ratio_in_tts'])
    for loan in rules['narrative']['forbid_english_slang_loanwords']:
        if re.search(r'\b' + re.escape(loan) + r'\b', all_text):
            errors.append(f'Forbidden colloquial loanword {loan!r} in Arabic kids script.')

    for sc in scenes:
        ratio = V.diacritics_ratio(sc.get('tts_text', ''))
        if ratio < min_ratio:
            errors.append(f"{sc['id']}: tts_text diacritics ratio {ratio:.2f} < minimum {min_ratio:.2f} (apply full internal Arabic diacritics!).")

    # 4. Subtitle bounds & clean/tts separation
    errors.extend(check_subtitle_safety(story, age_profile))

    # 5. Character Identity System integrity
    errors.extend(verify_story_cast_identity(story))

    # 6. Series Continuity check
    errors.extend(check_episode_continuity(story))

    return errors
