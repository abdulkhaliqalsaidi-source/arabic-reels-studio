"""Educational Story Generator Templates (Arabic Letters, Numbers, Colors, Animals)."""
import copy
import json
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'series-manager'))


def build_educational_story(kind='letter', age_group='3-6'):
    """Build verified Arabic educational video template in Story JSON schema."""
    if kind == 'number':
        return {
            'id': f'edu-numbers-1to3-{age_group}',
            'title': 'رحلة الأرقام السعيدة: ١ – ٢ – ٣',
            'title_tts': 'رِحلَةُ الأَرقامِ السَّعيدَة: واحِد، اِثنان، ثَلاثَة',
            'series_id': 'standalone',
            'episode_number': 1,
            'age_group': age_group,
            'mode': 'educational',
            'moral': 'التعلّم بالعدّ والانتباه يجعل الأشياء من حولنا أوضح وأجمل',
            'music': 'magic',
            'format': 'both',
            'cast_bible_ids': ['boma', 'arnoub'],
            'scenes': [
                {
                    'id': 'edu_num_intro',
                    'act': 'edu_intro',
                    'bg': 'school',
                    'time': 'day',
                    'weather': 'clear',
                    'speaker': 'boma',
                    'text': 'أهلاً يا أصدقائي! سنتعلّم اليوم العدّ من واحد إلى ثلاثة مع أرنوب.',
                    'tts_text': 'أَهلاً يا أَصدِقائي! سَنَتَعَلَّمُ اليَومَ العَدَّ مِن واحِدٍ إِلى ثَلاثَةٍ مَعَ أَرنوب.',
                    'min_dur': 4.8,
                    'transition': 'book_page',
                    'camera': {'zoom': 1.04, 'pan_x': 0, 'pan_y': 0, 'focus': 'boma'},
                    'sfx': ['book_open'],
                    'edu': {'kind': 'number', 'glyph': '١ ٢ ٣', 'word': 'أرقام جميلة', 'count': 3},
                    'cast': [
                        {'id': 'boma', 'x': 0.24, 'y': 0.48, 'vertical_x': 0.26, 'vertical_y': 0.46, 'scale': 0.98, 'emotion': 'happy', 'action': 'wave'},
                        {'id': 'arnoub', 'x': 0.78, 'y': 0.73, 'vertical_x': 0.76, 'vertical_y': 0.68, 'scale': 1.0, 'flip': True, 'emotion': 'happy', 'action': 'jump'},
                    ],
                },
                {
                    'id': 'edu_num_three',
                    'act': 'edu_item',
                    'bg': 'garden',
                    'time': 'day',
                    'weather': 'clear',
                    'speaker': 'arnoub',
                    'text': 'انظروا! هنا ثلاث جزراتٍ برتقالية: واحدة، اثنتان، ثلاث!',
                    'tts_text': 'اُنظُروا! هُنا ثَلاثُ جَزَراتٍ بُرتُقالِيَّة: واحِدَة، اِثنَتان، ثَلاث!',
                    'min_dur': 5.0,
                    'transition': 'bubbles',
                    'camera': {'zoom': 1.08, 'pan_x': 0, 'pan_y': 0, 'focus': 'arnoub'},
                    'sfx': ['pop', 'sparkle'],
                    'edu': {'kind': 'number', 'glyph': '٣', 'word': 'ثَلاثُ جَزَرات', 'count': 3},
                    'cast': [
                        {'id': 'arnoub', 'x': 0.24, 'y': 0.73, 'vertical_x': 0.28, 'vertical_y': 0.68, 'scale': 1.0, 'emotion': 'happy', 'action': 'point'},
                    ],
                },
                {
                    'id': 'edu_num_recap',
                    'act': 'edu_recap',
                    'bg': 'school',
                    'time': 'day',
                    'weather': 'clear',
                    'speaker': 'boma',
                    'text': 'أحسنتم العدّ يا أبطال! واحد، اثنان، ثلاثة، نلقاكم مع أرقامٍ جديدة.',
                    'tts_text': 'أَحسَنتُمُ العَدَّ يا أَبطال! واحِد، اِثنان، ثَلاثَة، نَلقاكُم مَعَ أَرقامٍ جَديدَة.',
                    'min_dur': 4.8,
                    'transition': 'stars',
                    'camera': {'zoom': 1.04, 'pan_x': 0, 'pan_y': 0, 'focus': 'boma'},
                    'sfx': ['clap'],
                    'edu': {'kind': 'number', 'glyph': '٣ ☆', 'word': 'أحسنت!', 'count': 3},
                    'cast': [
                        {'id': 'boma', 'x': 0.25, 'y': 0.48, 'vertical_x': 0.28, 'vertical_y': 0.46, 'scale': 1.0, 'emotion': 'happy', 'action': 'talk'},
                        {'id': 'arnoub', 'x': 0.76, 'y': 0.73, 'vertical_x': 0.74, 'vertical_y': 0.68, 'scale': 1.0, 'flip': True, 'emotion': 'happy', 'action': 'wave'},
                    ],
                },
            ],
        }

    # Default: Arabic Letter 'أ — أرنب' (Verified child-friendly educational showcase)
    return {
        'id': f'edu-letter-alif-{age_group}',
        'title': 'تعلّم حرف الألف: أ — أرنب',
        'title_tts': 'تَعَلَّم حَرفَ الأَلِف: أَلِف، أَرنَب',
        'series_id': 'standalone',
        'episode_number': 1,
        'age_group': age_group,
        'mode': 'educational',
        'moral': 'تعلّم الحروف العربية يفتح لنا أبواب القراءة والمعرفة',
        'music': 'magic',
        'format': 'both',
        'cast_bible_ids': ['boma', 'arnoub'],
        'scenes': [
            {
                'id': 'edu_alif_intro',
                'act': 'edu_intro',
                'bg': 'school',
                'time': 'day',
                'weather': 'clear',
                'speaker': 'boma',
                'text': 'مرحباً يا صغار! ضيفنا اليوم هو الحرف الأول من حروفنا الجميلة: حرف الألف.',
                'tts_text': 'مَرحَباً يا صِغار! ضَيفُنا اليَومَ هُوَ الحَرفُ الأَوَّلُ مِن حُروفِنا الجَميلَة: حَرفُ الأَلِف.',
                'min_dur': 4.8,
                'transition': 'book_page',
                'camera': {'zoom': 1.04, 'pan_x': 0, 'pan_y': 0, 'focus': 'boma'},
                'sfx': ['book_open', 'sparkle'],
                'edu': {'kind': 'letter', 'glyph': 'أ', 'word': 'حرف الألف'},
                'cast': [
                    {'id': 'boma', 'x': 0.24, 'y': 0.48, 'vertical_x': 0.26, 'vertical_y': 0.46, 'scale': 1.0, 'emotion': 'happy', 'action': 'talk'},
                    {'id': 'arnoub', 'x': 0.78, 'y': 0.73, 'vertical_x': 0.76, 'vertical_y': 0.68, 'scale': 0.98, 'flip': True, 'emotion': 'happy', 'action': 'wave'},
                ],
            },
            {
                'id': 'edu_alif_word',
                'act': 'edu_item',
                'bg': 'garden',
                'time': 'day',
                'weather': 'clear',
                'speaker': 'arnoub',
                'text': 'ألف، أرنب! أرنب لطيف يحب القفز والجزر.',
                'tts_text': 'أَلِفٌ، أَرنَب! أَ، أَ، أَرنَبٌ يُحِبُّ القَفزَ وَالجَزَر.',
                'min_dur': 4.8,
                'transition': 'stars',
                'camera': {'zoom': 1.08, 'pan_x': 0, 'pan_y': 0, 'focus': 'arnoub'},
                'sfx': ['magic', 'jump'],
                'fx': ['sparkles'],
                'edu': {'kind': 'letter', 'glyph': 'أَ', 'word': 'أَرنَب', 'color_hex': '#FF7043'},
                'cast': [
                    {'id': 'arnoub', 'x': 0.76, 'y': 0.72, 'vertical_x': 0.72, 'vertical_y': 0.67, 'scale': 1.05, 'flip': True, 'emotion': 'happy', 'action': 'jump'},
                ],
            },
            {
                'id': 'edu_alif_recap',
                'act': 'edu_recap',
                'bg': 'school',
                'time': 'day',
                'weather': 'clear',
                'speaker': 'boma',
                'text': 'ردّدوا معنا قبل الختام: ألف أرنب! أحسنتم جميعاً يا أذكياء.',
                'tts_text': 'رَدِّدوا مَعَنا قَبلَ الخِتام: أَلِف أَرنَب! أَحسَنتُم جَميعاً يا أَذكِياء.',
                'min_dur': 4.8,
                'transition': 'wipe_soft',
                'camera': {'zoom': 1.04, 'pan_x': 0, 'pan_y': 0, 'focus': 'boma'},
                'sfx': ['clap', 'sparkle'],
                'edu': {'kind': 'letter', 'glyph': 'أ — أَرنَب', 'word': 'أحسنتم!'},
                'cast': [
                    {'id': 'boma', 'x': 0.25, 'y': 0.48, 'vertical_x': 0.28, 'vertical_y': 0.46, 'scale': 1.0, 'emotion': 'happy', 'action': 'wave'},
                    {'id': 'arnoub', 'x': 0.76, 'y': 0.73, 'vertical_x': 0.74, 'vertical_y': 0.68, 'scale': 1.02, 'flip': True, 'emotion': 'happy', 'action': 'wave'},
                ],
            },
        ],
    }
