"""Original Children's Story Idea Generator (Stages 1 & 2 of Storytelling Engine)."""
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'series-manager'))
from series_manager import get_continuity_context  # noqa: E402

CURATED_VALUE_CATALOG = [
    {
        'id': 'sharing',
        'moral': 'المشاركة تجعل السعادة أكبر',
        'title_hint': 'الأرنب الذي تعلّم المشاركة',
        'age_group': '3-6',
        'series_id': 'rabbit_adventures',
        'bg': 'forest',
        'music': 'playful',
        'conflict': 'اكتشاف وفرة من الجزر الطازج والرغبة بالاحتفاظ به وحيداً مقابل الحاجة لمساعدة الأصدقاء',
    },
    {
        'id': 'cooperation',
        'moral': 'التعاون يحوّل الصعب إلى سهل وممتع',
        'title_hint': 'أرنوب وجسر الغابة المشترك',
        'age_group': '3-6',
        'series_id': 'rabbit_adventures',
        'bg': 'forest',
        'music': 'adventure',
        'conflict': 'صخرة أو جذع خفيف يسد درب الساقية ولا يستطيع أرنوب دفعه وحده دون أصدقائه',
    },
    {
        'id': 'honesty',
        'moral': 'الصدق يمنح القلب طمأنينة وثقة الجميع',
        'title_hint': 'سلمى واللوحة الملوّنة',
        'age_group': '3-6',
        'series_id': 'salma_diaries',
        'bg': 'house',
        'music': 'lullaby',
        'conflict': 'انسكاب كوب ماء ملون بالخطأ والاختيار بين الاعتراف اللطيف أم الاختباء',
    },
    {
        'id': 'hygiene',
        'moral': 'النظافة تحمي صحتنا وتُبقي يومنا مشرقاً',
        'title_hint': 'مشمش وفرشاة الصباح اللامعة',
        'age_group': '3-6',
        'series_id': 'rabbit_adventures',
        'bg': 'bedroom',
        'music': 'playful',
        'conflict': 'تأجيل ترتيب الغرفة وغسل اليدين حتى يضيع مفتاح الصندوق بين الفوضى',
    },
    {
        'id': 'curiosity_science',
        'moral': 'الملاحظة والعمل الجماعي يكشفان أسرار الطبيعة',
        'title_hint': 'كريم وسلمى وبذور النجوم في الحديقة',
        'age_group': '7-10',
        'series_id': 'friends_adventures',
        'bg': 'garden',
        'music': 'magic',
        'conflict': 'تساؤل الأصدقاء لماذا تنمو شتلة في الشمس أسرع من الظل، وإجراء تجربة بسيطة معاً',
    },
]


def generate_story_idea(value_key='sharing', series_id=None, age_group='3-6'):
    """Select an original value, verify series continuity, and return structured 5-act outline."""
    match = next((v for v in CURATED_VALUE_CATALOG if v['id'] == value_key), CURATED_VALUE_CATALOG[0])
    sid = series_id or match['series_id']
    ctx = get_continuity_context(sid)

    # Avoid repeating an already-taught moral in the same series when auto-picking
    if value_key == 'auto':
        done = set(ctx['learned_morals_so_far'])
        for cand in CURATED_VALUE_CATALOG:
            if cand['moral'] not in done and cand['age_group'] == age_group:
                match = cand
                break

    prior_ref = ''
    if ctx['last_episode']:
        prior_ref = f"استكمالاً لما تعلّمه الأبطال في الحلقة السابقة ({ctx['last_episode']['title']})"

    return {
        'idea_id': f"{match['id']}_{age_group}",
        'title': match['title_hint'],
        'series_id': sid,
        'episode_number': ctx['next_episode_number'],
        'age_group': age_group,
        'moral': match['moral'],
        'music': match['music'],
        'primary_bg': match['bg'],
        'continuity_note': prior_ref,
        'five_act_outline': [
            {'act': 'hook', 'goal': 'افتتاحية مشرقة تُعرّف البطل والعالم والهدف اللطيف'},
            {'act': 'problem', 'goal': f'مشكلة سلوكية بسيطة: {match["conflict"]}'},
            {'act': 'attempt', 'goal': 'محاولة أولى غير ناجحة بسبب التردد أو العمل الفردي، ثم موقف عاطفي دافئ'},
            {'act': 'lesson', 'goal': 'إرشاد لطيف من الشخصية الحكيمة (البومة حكمة أو جدو) يقود لاكتشاف الحل'},
            {'act': 'resolution', 'goal': f'تطبيق عملي للقيمة ونهاية دافئة ترسّخ الرسالة: {match["moral"]}'},
        ],
    }
