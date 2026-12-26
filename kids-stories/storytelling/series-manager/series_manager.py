"""Series Manager, Episode Continuity & Character Relationships Database for kids-stories."""
import json
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, SKILL_ROOT)
from schemas.validator import validate_file  # noqa: E402

SERIES_DB_PATH = os.environ.get(
    'KIDS_STORIES_SERIES_DB_PATH',
    os.path.join(SKILL_ROOT, 'storytelling', 'series-manager', 'series_db.json'),
)
SERIES_SCHEMA = os.path.join(SKILL_ROOT, 'schemas', 'series-db.schema.json')

DEFAULT_SERIES_DB = {
    'series': {
        'rabbit_adventures': {
            'id': 'rabbit_adventures',
            'title_ar': 'سلسلة مغامرات أرنوب',
            'age_group': '3-6',
            'main_cast': ['arnoub', 'boma', 'mishmish'],
            'premise': 'رحلات أرنوب الصغير وأصدقائه في الغابة المضيئة حيث يتعلّم كل يوم قيمة إنسانية جميلة بإرشاد البومة الحكيمة حكمة.',
            'episode_count': 0,
        },
        'salma_diaries': {
            'id': 'salma_diaries',
            'title_ar': 'يوميات سلمى',
            'age_group': '3-6',
            'main_cast': ['salma', 'karim', 'jaddo'],
            'premise': 'مواقف يومية دافئة لسلمى في البيت والمدرسة والحديقة تتعلم فيها النظام والصدق وحب الاكتشاف.',
            'episode_count': 0,
        },
        'friends_adventures': {
            'id': 'friends_adventures',
            'title_ar': 'مغامرات الأصدقاء',
            'age_group': '7-10',
            'main_cast': ['karim', 'salma', 'arnoub', 'mishmish'],
            'premise': 'مغامرات تعاونية لحل الألغاز وحماية الطبيعة واستكشاف العلم والفضاء معاً.',
            'episode_count': 0,
        },
        'wise_owl_tales': {
            'id': 'wise_owl_tales',
            'title_ar': 'حكايات البومة الحكيمة',
            'age_group': '3-6',
            'main_cast': ['boma', 'arnoub', 'salma', 'jaddo'],
            'premise': 'قصص قبل النوم الهادئة وحكايات القيم والأخلاق الحميدة.',
            'episode_count': 0,
        },
    },
    'character_relationships': {
        'arnoub:mishmish': 'أصدقاء لعب مقربون في الغابة',
        'arnoub:boma': 'مرشدة حكيمة ترشد أرنوب بلطف وصبر',
        'salma:karim': 'أخوان / زميلان يتعاونان في البيت والمدرسة',
        'salma:jaddo': 'علاقة دفء وحكايات مسائية بين الجد وحفيدته',
    },
    'episodes': [],
}


def load_series_db():
    if not os.path.exists(SERIES_DB_PATH):
        os.makedirs(os.path.dirname(SERIES_DB_PATH), exist_ok=True)
        with open(SERIES_DB_PATH, 'w', encoding='utf8') as fh:
            json.dump(DEFAULT_SERIES_DB, fh, ensure_ascii=False, indent=2)
    with open(SERIES_DB_PATH, encoding='utf8') as fh:
        return json.load(fh)


def validate_series_db(db=None):
    db = db or load_series_db()
    return validate_file(db, SERIES_SCHEMA)


def get_continuity_context(series_id):
    """Retrieve prior episodes, learned lessons, and suggested next theme without repeating or contradicting."""
    db = load_series_db()
    eps = [e for e in db.get('episodes', []) if e.get('series_id') == series_id]
    learned = [e.get('moral_learned') for e in eps if e.get('moral_learned')]
    tags = [t for e in eps for t in (e.get('continuity_tags') or [])]
    return {
        'series': db['series'].get(series_id),
        'prior_episode_count': len(eps),
        'next_episode_number': len(eps) + 1,
        'learned_morals_so_far': learned,
        'continuity_tags': tags,
        'last_episode': eps[-1] if eps else None,
        'relationships': db.get('character_relationships', {}),
    }


def check_episode_continuity(story, db=None):
    """Ensure episode number & continuity do not contradict or repeat prior series episodes."""
    db = db or load_series_db()
    sid = story.get('series_id')
    if not sid or sid == 'standalone':
        return []
    issues = []
    if sid not in db.get('series', {}):
        issues.append(f'Unknown series_id {sid!r}. Available: {list(db.get("series", {}))}')
        return issues
    base_sid = str(story.get('id', '')).removesuffix('-shorts')
    prior = [
        e for e in db.get('episodes', [])
        if e.get('series_id') == sid and str(e.get('story_id', '')).removesuffix('-shorts') != base_sid
    ]
    for e in prior:
        if e.get('title') == story.get('title'):
            issues.append(f"Duplicate episode title {story.get('title')!r} in series {sid}.")
        if e.get('moral_learned') == story.get('moral'):
            issues.append(f"Moral {story.get('moral')!r} already completed in Ep {e.get('episode_number')}; pick next progression value (e.g. التعاون).")
    return issues


def register_episode(story, summary='', continuity_tags=None, save=True):
    """Record completed episode into series_db.json so subsequent episodes know what happened."""
    db = load_series_db()
    sid = story.get('series_id') or 'standalone'
    ep_num = int(story.get('episode_number') or 1)
    entry = {
        'series_id': sid,
        'episode_number': ep_num,
        'story_id': story['id'],
        'title': story['title'],
        'moral_learned': story.get('moral', ''),
        'summary': summary or f"تعلّم الأبطال قيمة: {story.get('moral', '')}",
        'continuity_tags': continuity_tags or [story.get('moral', '')],
        'cast': story.get('cast_bible_ids', []),
    }
    db['episodes'] = [e for e in db['episodes'] if not (e.get('series_id') == sid and e.get('story_id') == story['id'])]
    db['episodes'].append(entry)
    if sid in db['series']:
        db['series'][sid]['episode_count'] = len([e for e in db['episodes'] if e.get('series_id') == sid])
    if save:
        with open(SERIES_DB_PATH, 'w', encoding='utf8') as fh:
            json.dump(db, fh, ensure_ascii=False, indent=2)
    return entry
