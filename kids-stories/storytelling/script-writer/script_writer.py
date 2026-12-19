"""Dedicated 6-Stage Storytelling Script Writer & Story-to-Shorts Adapter for kids-stories."""
import copy
import json
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'idea-generator'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'characters', 'character-bible'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'audio'))
from idea_generator import generate_story_idea  # noqa: E402
from bible_manager import load_bible  # noqa: E402
import voice as V  # noqa: E402


def build_arnoub_sharing_full_story(age_group='3-6'):
    """Author Flagship Story 1: 'الأرنب الذي تعلّم المشاركة' (Full 3-4 min YouTube 16:9 version).

    Every single `text` (clean screen subtitles) is paired with fully-diacritized Arabic `tts_text`
    calibrated for natural ElevenLabs narration (~2.15 words/sec + breathing pauses => ~3.2 minutes across 20 expressive scenes).
    """
    idea = generate_story_idea('sharing', series_id='rabbit_adventures', age_group=age_group)
    scenes = [
        {
            'id': 'sc01_morning_forest',
            'act': 'hook',
            'bg': 'forest',
            'time': 'day',
            'weather': 'leaves',
            'speaker': 'boma',
            'text': 'في صباحٍ مشرق في الغابة المضيئة، استيقظ أرنوب الصغير نشيطاً.',
            'tts_text': 'في صَباحٍ مُشرِقٍ في الغابَةِ المُضيئَة، اِستَيقَظَ أَرنوبُ الصَّغيرُ نَشيطاً.',
            'transition': 'book_page',
            'camera': {'zoom': 1.04, 'pan_x': 0, 'pan_y': 0, 'focus': 'arnoub'},
            'sfx': ['book_open', 'sparkle'],
            'fx': ['sparkles'],
            'cast': [
                {'id': 'arnoub', 'x': 0.36, 'y': 0.72, 'vertical_x': 0.34, 'vertical_y': 0.68, 'scale': 1.05, 'emotion': 'happy', 'action': 'jump'},
                {'id': 'boma', 'x': 0.74, 'y': 0.42, 'vertical_x': 0.74, 'vertical_y': 0.44, 'scale': 0.92, 'flip': True, 'emotion': 'happy', 'action': 'wave'},
            ],
        },
        {
            'id': 'sc02_owl_intro',
            'act': 'hook',
            'bg': 'forest',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'boma',
            'text': 'قالت البومة حكمة: يوماً سعيداً يا أرنوب، ماذا ستفعل اليوم؟',
            'tts_text': 'قالَتِ البومَةُ حِكمَة: يَوماً سَعيداً يا أَرنوب، ماذا سَتَفعَلُ اليَوم؟',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.12, 'pan_x': 60, 'pan_y': -20, 'focus': 'boma'},
            'dialogue_bubble': True,
            'cast': [
                {'id': 'arnoub', 'x': 0.34, 'y': 0.73, 'vertical_x': 0.32, 'vertical_y': 0.68, 'scale': 1.0, 'emotion': 'happy', 'action': 'idle'},
                {'id': 'boma', 'x': 0.70, 'y': 0.45, 'vertical_x': 0.70, 'vertical_y': 0.46, 'scale': 1.0, 'flip': True, 'emotion': 'happy', 'action': 'talk'},
            ],
        },
        {
            'id': 'sc03_arnoub_search',
            'act': 'hook',
            'bg': 'garden',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'arnoub',
            'text': 'سأبحث عن أطيب جزرات الصباح، وأملأ سلتي الجديدة بالخير!',
            'tts_text': 'سَأَبحَثُ عَن أَطيَبِ جَزَراتِ الصَّباح، وَأَملَأُ سَلَّتِيَ الجَديدَةَ بِالخَير!',
            'transition': 'iris',
            'camera': {'zoom': 1.06, 'pan_x': -40, 'pan_y': 0, 'focus': 'arnoub'},
            'dialogue_bubble': True,
            'sfx': ['footsteps'],
            'props': [{'kind': 'basket', 'x': 0.25, 'y': 0.78, 'scale': 1.0}],
            'cast': [
                {'id': 'arnoub', 'x': 0.48, 'y': 0.72, 'vertical_x': 0.50, 'vertical_y': 0.66, 'scale': 1.1, 'emotion': 'happy', 'action': 'walk'},
            ],
        },
        {
            'id': 'sc04_discovery',
            'act': 'hook',
            'bg': 'garden',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'boma',
            'text': 'وفجأة، وجد أرنوب بستاناً صغيراً مليئاً بالجزر الذهبي اللامع!',
            'tts_text': 'وَفَجأَة، وَجَدَ أَرنوبُ بُستاناً صَغيراً مَليئاً بِالجَزَرِ الذَّهَبِيِّ اللّامِع!',
            'transition': 'stars',
            'camera': {'zoom': 1.16, 'pan_x': 0, 'pan_y': 10, 'focus': 'arnoub', 'shake': 4},
            'sfx': ['magic', 'pop'],
            'fx': ['sparkles', 'exclamation'],
            'props': [{'kind': 'carrot_patch', 'x': 0.68, 'y': 0.76, 'count': 6, 'scale': 1.1}],
            'cast': [
                {'id': 'arnoub', 'x': 0.36, 'y': 0.72, 'vertical_x': 0.38, 'vertical_y': 0.64, 'scale': 1.08, 'emotion': 'surprised', 'action': 'jump'},
            ],
        },
        {
            'id': 'sc05_arnoub_counts',
            'act': 'hook',
            'bg': 'garden',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'arnoub',
            'text': 'واحد، اثنان، ست جزراتٍ كبيرة! كل هذا الجزر لي وحدي اليوم.',
            'tts_text': 'واحِد، اِثنان، سِتُّ جَزَراتٍ كَبيرَة! كُلُّ هَذا الجَزَرِ لي وَحدي اليَوم.',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.14, 'pan_x': 20, 'pan_y': 0, 'focus': 'arnoub'},
            'dialogue_bubble': True,
            'sfx': ['bounce'],
            'props': [{'kind': 'carrot_patch', 'x': 0.68, 'y': 0.76, 'count': 6, 'scale': 1.1}],
            'cast': [
                {'id': 'arnoub', 'x': 0.38, 'y': 0.72, 'vertical_x': 0.42, 'vertical_y': 0.66, 'scale': 1.08, 'emotion': 'happy', 'action': 'talk'},
            ],
        },
        {
            'id': 'sc06_mishmish_arrives',
            'act': 'problem',
            'bg': 'garden',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'boma',
            'text': 'مرّ صديقه القطة مشمش متعباً بعد اللعب، واقترب بابتسامةٍ لطيفة.',
            'tts_text': 'مَرَّ صَديقُهُ القِطُّ مِشمِشُ مُتعَباً بَعدَ اللَّعِب، وَاقتَرَبَ بِابتِسامَةٍ لَطيفَة.',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.05, 'pan_x': -30, 'pan_y': 0, 'focus': 'mishmish'},
            'sfx': ['footsteps'],
            'props': [{'kind': 'carrot_patch', 'x': 0.24, 'y': 0.78, 'count': 5, 'scale': 0.95}],
            'cast': [
                {'id': 'arnoub', 'x': 0.35, 'y': 0.72, 'vertical_x': 0.32, 'vertical_y': 0.67, 'scale': 1.0, 'emotion': 'thinking', 'action': 'idle'},
                {'id': 'mishmish', 'x': 0.68, 'y': 0.73, 'vertical_x': 0.70, 'vertical_y': 0.67, 'scale': 1.0, 'flip': True, 'emotion': 'happy', 'action': 'walk'},
            ],
        },
        {
            'id': 'sc07_mishmish_asks',
            'act': 'problem',
            'bg': 'garden',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'mishmish',
            'text': 'صباح الخير يا أرنوب، هل تشاركني جزرةً واحدةً من سلتك الجميلة؟',
            'tts_text': 'صَباحَ الخَيرِ يا أَرنوب، هَل تُشارِكُني جَزَرَةً واحِدَةً مِن سَلَّتِكَ الجَميلَة؟',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.15, 'pan_x': 80, 'pan_y': 10, 'focus': 'mishmish'},
            'dialogue_bubble': True,
            'cast': [
                {'id': 'arnoub', 'x': 0.34, 'y': 0.72, 'vertical_x': 0.30, 'vertical_y': 0.67, 'scale': 1.0, 'emotion': 'thinking', 'action': 'idle'},
                {'id': 'mishmish', 'x': 0.68, 'y': 0.73, 'vertical_x': 0.70, 'vertical_y': 0.67, 'scale': 1.05, 'flip': True, 'emotion': 'happy', 'action': 'talk'},
            ],
        },
        {
            'id': 'sc08_arnoub_refuses',
            'act': 'problem',
            'bg': 'garden',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'arnoub',
            'text': 'لا يا مشمش، أخاف أن ينقص جزري بسرعة إن تقاسمته معك.',
            'tts_text': 'لا يا مِشمِش، أَخافُ أَن يَنقُصَ جَزَري بِسُرعَةٍ إِن تَقاسَمتُهُ مَعَك.',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.14, 'pan_x': -70, 'pan_y': 10, 'focus': 'arnoub'},
            'dialogue_bubble': True,
            'sfx': ['pop'],
            'props': [{'kind': 'basket', 'x': 0.20, 'y': 0.78, 'scale': 1.0}],
            'cast': [
                {'id': 'arnoub', 'x': 0.36, 'y': 0.72, 'vertical_x': 0.34, 'vertical_y': 0.67, 'scale': 1.05, 'emotion': 'sad', 'action': 'talk'},
                {'id': 'mishmish', 'x': 0.68, 'y': 0.73, 'vertical_x': 0.70, 'vertical_y': 0.67, 'scale': 1.0, 'flip': True, 'emotion': 'sad', 'action': 'idle'},
            ],
        },
        {
            'id': 'sc09_mishmish_leaves',
            'act': 'problem',
            'bg': 'forest',
            'time': 'sunset',
            'weather': 'leaves',
            'speaker': 'boma',
            'text': 'حزن مشمش قليلاً وعاد إلى البيت، وبقي أرنوب وحده مع سلة ثقيلة.',
            'tts_text': 'حَزِنَ مِشمِشُ قَليلاً وَعادَ إِلى البَيت، وَبَقِيَ أَرنوبُ وَحدَهُ مَعَ سَلَّةٍ ثَقيلَة.',
            'transition': 'book_page',
            'camera': {'zoom': 1.04, 'pan_x': 0, 'pan_y': 0, 'focus': 'arnoub'},
            'props': [{'kind': 'basket', 'x': 0.56, 'y': 0.78, 'scale': 1.25}],
            'cast': [
                {'id': 'arnoub', 'x': 0.42, 'y': 0.73, 'vertical_x': 0.42, 'vertical_y': 0.67, 'scale': 1.0, 'emotion': 'sad', 'action': 'idle'},
                {'id': 'mishmish', 'x': 0.84, 'y': 0.74, 'vertical_x': 0.84, 'vertical_y': 0.68, 'scale': 0.86, 'emotion': 'sad', 'action': 'walk'},
            ],
        },
        {
            'id': 'sc10_heavy_basket',
            'act': 'attempt',
            'bg': 'forest',
            'time': 'sunset',
            'weather': 'clear',
            'speaker': 'arnoub',
            'text': 'أوه! السلة ثقيلة جداً، وجزرتان في القاع لا أستطيع حملها وحدي!',
            'tts_text': 'أُوه! السَّلَّةُ ثَقيلَةٌ جِدّاً، وَجَزَرَتانِ في القاعِ لا أَستَطيعُ حَملَها وَحدي!',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.12, 'pan_x': 0, 'pan_y': 20, 'focus': 'arnoub'},
            'dialogue_bubble': True,
            'sfx': ['bounce'],
            'fx': ['exclamation'],
            'props': [{'kind': 'basket', 'x': 0.60, 'y': 0.77, 'scale': 1.3}],
            'cast': [
                {'id': 'arnoub', 'x': 0.42, 'y': 0.73, 'vertical_x': 0.44, 'vertical_y': 0.67, 'scale': 1.06, 'emotion': 'thinking', 'action': 'point'},
            ],
        },
        {
            'id': 'sc11_eating_alone',
            'act': 'attempt',
            'bg': 'house',
            'time': 'sunset',
            'weather': 'clear',
            'speaker': 'boma',
            'text': 'جلس أرنوب وحيداً، فلم يكن الطعام لذيذاً بلا أصدقاء.',
            'tts_text': 'جَلَسَ أَرنوبُ وَحيداً، فَلَم يَكُنِ الطَّعامُ لَذيذاً بِلا أَصدِقاء.',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.06, 'pan_x': 0, 'pan_y': 0, 'focus': 'arnoub'},
            'props': [{'kind': 'sharing_platter', 'x': 0.62, 'y': 0.74, 'scale': 1.1}],
            'cast': [
                {'id': 'arnoub', 'x': 0.42, 'y': 0.72, 'vertical_x': 0.45, 'vertical_y': 0.67, 'scale': 1.02, 'emotion': 'sad', 'action': 'idle'},
            ],
        },
        {
            'id': 'sc12_salma_visits',
            'act': 'attempt',
            'bg': 'house',
            'time': 'sunset',
            'weather': 'clear',
            'speaker': 'salma',
            'text': 'طرقَت سلمى وكريم الباب بلطف: هل نلعب معاً لعبة القطار يا أرنوب؟',
            'tts_text': 'طَرَقَت سَلمى وَكَريمُ البابَ بِلُطف: هَل نَلعَبُ مَعاً لُعبَةَ القِطارِ يا أَرنوب؟',
            'transition': 'bubbles',
            'camera': {'zoom': 1.05, 'pan_x': 30, 'pan_y': 0, 'focus': 'salma'},
            'dialogue_bubble': True,
            'sfx': ['pop'],
            'cast': [
                {'id': 'arnoub', 'x': 0.28, 'y': 0.73, 'vertical_x': 0.26, 'vertical_y': 0.68, 'scale': 0.98, 'emotion': 'thinking', 'action': 'idle'},
                {'id': 'salma', 'x': 0.56, 'y': 0.72, 'vertical_x': 0.55, 'vertical_y': 0.66, 'scale': 1.02, 'flip': True, 'emotion': 'happy', 'action': 'wave'},
                {'id': 'karim', 'x': 0.78, 'y': 0.72, 'vertical_x': 0.80, 'vertical_y': 0.66, 'scale': 1.02, 'flip': True, 'emotion': 'happy', 'action': 'idle'},
            ],
        },
        {
            'id': 'sc13_boma_counsel',
            'act': 'lesson',
            'bg': 'forest',
            'time': 'sunset',
            'weather': 'fireflies',
            'speaker': 'boma',
            'text': 'ابتسمت البومة حكمة وقالت: الطعام قد ينفد، لكن فرحة المشاركة تبقى وتكبر!',
            'tts_text': 'اِبتَسَمَتِ البومَةُ حِكمَةُ وَقالَت: الطَّعامُ قَد يَنفَد، لَكِنَّ فَرحَةَ المُشارَكَةِ تَبقى وَتَكبَر!',
            'transition': 'stars',
            'camera': {'zoom': 1.12, 'pan_x': 40, 'pan_y': -15, 'focus': 'boma'},
            'dialogue_bubble': True,
            'sfx': ['magic'],
            'fx': ['sparkles', 'hearts'],
            'cast': [
                {'id': 'arnoub', 'x': 0.34, 'y': 0.73, 'vertical_x': 0.32, 'vertical_y': 0.68, 'scale': 1.0, 'emotion': 'thinking', 'action': 'idle'},
                {'id': 'boma', 'x': 0.68, 'y': 0.44, 'vertical_x': 0.70, 'vertical_y': 0.45, 'scale': 1.05, 'flip': True, 'emotion': 'happy', 'action': 'talk'},
            ],
        },
        {
            'id': 'sc14_arnoub_realizes',
            'act': 'lesson',
            'bg': 'forest',
            'time': 'sunset',
            'weather': 'fireflies',
            'speaker': 'arnoub',
            'text': 'فهمتُ الآن! السعادة الحقيقية هي أن أرى أصدقائي يبتسمون معي.',
            'tts_text': 'فَهِمتُ الآن! السَّعادَةُ الحَقيقِيَّة، هِيَ أَن أَرى أَصدِقائي يَبتَسِمونَ مَعي.',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.18, 'pan_x': -30, 'pan_y': 0, 'focus': 'arnoub'},
            'dialogue_bubble': True,
            'sfx': ['sparkle'],
            'fx': ['hearts'],
            'cast': [
                {'id': 'arnoub', 'x': 0.48, 'y': 0.72, 'vertical_x': 0.50, 'vertical_y': 0.66, 'scale': 1.12, 'emotion': 'happy', 'action': 'point'},
            ],
        },
        {
            'id': 'sc15_inviting_friends',
            'act': 'lesson',
            'bg': 'garden',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'arnoub',
            'text': 'ركض أرنوب ودعا مشمش وسلمى وكريم إلى مائدة الجزر الطازج في الحديقة.',
            'tts_text': 'رَكَضَ أَرنوبُ وَدَعا مِشمِشَ وَسَلمى وَكَريماً، إِلى مائِدَةِ الجَزَرِ الطّازَجِ في الحَديقَة.',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.05, 'pan_x': 0, 'pan_y': 0, 'focus': 'arnoub'},
            'sfx': ['footsteps', 'laugh'],
            'cast': [
                {'id': 'arnoub', 'x': 0.46, 'y': 0.72, 'vertical_x': 0.46, 'vertical_y': 0.66, 'scale': 1.05, 'emotion': 'happy', 'action': 'run'},
                {'id': 'mishmish', 'x': 0.76, 'y': 0.73, 'vertical_x': 0.78, 'vertical_y': 0.67, 'scale': 0.98, 'flip': True, 'emotion': 'happy', 'action': 'wave'},
            ],
        },
        {
            'id': 'sc16_sharing_feast',
            'act': 'resolution',
            'bg': 'garden',
            'time': 'day',
            'weather': 'leaves',
            'speaker': 'mishmish',
            'text': 'شكر مشمش صديقه أرنوب: هذا أطيب جزرٍ تذوقته لأننا نتقاسمه معاً!',
            'tts_text': 'شَكَرَ مِشمِشُ صَديقَهُ أَرنوب: هَذا أَطيَبُ جَزَرٍ تَذَوَّقتُهُ لِأَنَّنا نَتَقاسَمُهُ مَعاً!',
            'transition': 'bubbles',
            'camera': {'zoom': 1.08, 'pan_x': 0, 'pan_y': 0, 'focus': 'mishmish'},
            'dialogue_bubble': True,
            'sfx': ['clap', 'laugh'],
            'fx': ['hearts', 'sparkles'],
            'props': [{'kind': 'sharing_platter', 'x': 0.50, 'y': 0.76, 'scale': 1.15}],
            'cast': [
                {'id': 'arnoub', 'x': 0.28, 'y': 0.72, 'vertical_x': 0.26, 'vertical_y': 0.67, 'scale': 1.0, 'emotion': 'happy', 'action': 'hug'},
                {'id': 'mishmish', 'x': 0.45, 'y': 0.73, 'vertical_x': 0.46, 'vertical_y': 0.67, 'scale': 0.98, 'emotion': 'happy', 'action': 'talk'},
                {'id': 'salma', 'x': 0.74, 'y': 0.72, 'vertical_x': 0.78, 'vertical_y': 0.67, 'scale': 1.0, 'flip': True, 'emotion': 'happy', 'action': 'clap' if False else 'wave'},
            ],
        },
        {
            'id': 'sc17_team_play',
            'act': 'resolution',
            'bg': 'garden',
            'time': 'day',
            'weather': 'clear',
            'speaker': 'karim',
            'text': 'أحضر كريم كرةً ملونة، ولعب الأصدقاء معاً كفريق واحد.',
            'tts_text': 'أَحضَرَ كَريمُ كُرَةً مُلَوَّنَة، وَلَعِبَ الأَصدِقاءُ مَعاً كَفَريقٍ واحِد.',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.03, 'pan_x': 0, 'pan_y': 0, 'focus': 'karim'},
            'sfx': ['bounce', 'laugh'],
            'cast': [
                {'id': 'arnoub', 'x': 0.26, 'y': 0.72, 'vertical_x': 0.24, 'vertical_y': 0.67, 'scale': 0.98, 'emotion': 'happy', 'action': 'jump'},
                {'id': 'karim', 'x': 0.50, 'y': 0.72, 'vertical_x': 0.50, 'vertical_y': 0.66, 'scale': 1.02, 'emotion': 'happy', 'action': 'wave'},
                {'id': 'salma', 'x': 0.74, 'y': 0.72, 'vertical_x': 0.78, 'vertical_y': 0.67, 'scale': 1.0, 'flip': True, 'emotion': 'happy', 'action': 'jump'},
            ],
        },
        {
            'id': 'sc18_badge_earned',
            'act': 'resolution',
            'bg': 'forest',
            'time': 'sunset',
            'weather': 'fireflies',
            'speaker': 'boma',
            'text': 'منحت البومة أرنوبَ نجمة المشاركة الذهبية لمغامراته القادمة.',
            'tts_text': 'مَنَحَتِ البومَةُ أَرنوبَ نَجمَةَ المُشارَكَةِ الذَّهَبِيَّةِ لِمُغامَراتِهِ القادِمَة.',
            'transition': 'stars',
            'camera': {'zoom': 1.15, 'pan_x': 0, 'pan_y': 0, 'focus': 'arnoub'},
            'sfx': ['magic', 'sparkle'],
            'fx': ['sparkles'],
            'cast': [
                {'id': 'arnoub', 'x': 0.38, 'y': 0.72, 'vertical_x': 0.38, 'vertical_y': 0.67, 'scale': 1.08, 'emotion': 'happy', 'action': 'wave'},
                {'id': 'boma', 'x': 0.68, 'y': 0.44, 'vertical_x': 0.70, 'vertical_y': 0.45, 'scale': 1.0, 'flip': True, 'emotion': 'happy', 'action': 'happy' if False else 'point'},
            ],
        },
        {
            'id': 'sc19_moral_recap',
            'act': 'resolution',
            'bg': 'bedroom',
            'time': 'night',
            'weather': 'stars',
            'speaker': 'boma',
            'text': 'تعلّم أرنوب أن المشاركة تحوّل الفرحة الواحدة إلى أفراح!',
            'tts_text': 'تَعَلَّمَ أَرنوبُ أَنَّ المُشارَكَةَ تُحَوِّلُ الفَرحَةَ الواحِدَةَ إِلى أَفراح!',
            'transition': 'book_page',
            'camera': {'zoom': 1.06, 'pan_x': 0, 'pan_y': 0, 'focus': 'boma'},
            'sfx': ['clap', 'sparkle'],
            'fx': ['hearts', 'sparkles'],
            'cast': [
                {'id': 'arnoub', 'x': 0.36, 'y': 0.73, 'vertical_x': 0.36, 'vertical_y': 0.68, 'scale': 1.02, 'emotion': 'sleepy', 'action': 'hug'},
                {'id': 'boma', 'x': 0.68, 'y': 0.46, 'vertical_x': 0.70, 'vertical_y': 0.46, 'scale': 1.02, 'flip': True, 'emotion': 'happy', 'action': 'talk'},
            ],
        },
        {
            'id': 'sc20_warm_goodbye',
            'act': 'resolution',
            'bg': 'bedroom',
            'time': 'night',
            'weather': 'stars',
            'speaker': 'arnoub',
            'text': 'تصبحون على خير يا أصدقائي! أخبرونا من ستشاركون اليوم؟',
            'tts_text': 'تُصبِحونَ عَلى خَيرٍ يا أَصدِقائي! أَخبِرونا مَن سَتُشارِكونَ اليَوم؟',
            'transition': 'wipe_soft',
            'camera': {'zoom': 1.04, 'pan_x': 0, 'pan_y': 0, 'focus': 'arnoub'},
            'dialogue_bubble': True,
            'sfx': ['sparkle'],
            'fx': ['hearts'],
            'cast': [
                {'id': 'arnoub', 'x': 0.42, 'y': 0.73, 'vertical_x': 0.42, 'vertical_y': 0.68, 'scale': 1.05, 'emotion': 'happy', 'action': 'wave'},
                {'id': 'mishmish', 'x': 0.66, 'y': 0.74, 'vertical_x': 0.70, 'vertical_y': 0.68, 'scale': 0.96, 'flip': True, 'emotion': 'happy', 'action': 'wave'},
            ],
        },
    ]

    # Extend gentle narration pauses so 20 scenes settle comfortably in 3-3.5 minutes (180-210s) for 3-6 preschool pacing!
    for sc in scenes:
        sc['min_dur'] = 8.8 if sc['act'] in ('hook', 'lesson', 'resolution') else 8.4

    return {
        'id': 'arnoub-learns-sharing',
        'title': idea['title'],
        'title_tts': 'الأَرنَبُ الَّذي تَعَلَّمَ المُشارَكَة',
        'series_id': 'rabbit_adventures',
        'episode_number': idea['episode_number'],
        'age_group': age_group,
        'mode': 'story',
        'moral': idea['moral'],
        'music': 'playful',
        'format': 'both',
        'cast_bible_ids': ['arnoub', 'boma', 'mishmish', 'salma', 'karim'],
        'scenes': scenes,
    }


def make_shorts_cut(full_story):
    """Create a tight 45-60s 9:16 YouTube Shorts adaptation from key 5-act scenes with re-laid vertical staging."""
    key_acts = {}
    selected = []
    # Pick 6 punchiest scenes preserving complete 5-act story arc (hook -> problem -> attempt -> lesson -> resolution)
    target_ids = [
        'sc01_morning_forest',
        'sc04_discovery',
        'sc08_arnoub_refuses',
        'sc10_heavy_basket',
        'sc13_boma_counsel',
        'sc16_sharing_feast',
        'sc19_moral_recap',
    ]
    by_id = {s['id']: s for s in full_story['scenes']}
    for sid in target_ids:
        if sid in by_id:
            sc = copy.deepcopy(by_id[sid])
            sc['min_dur'] = 6.8
            selected.append(sc)
    shorts = copy.deepcopy(full_story)
    shorts['id'] = full_story['id'] + '-shorts'
    shorts['format'] = 'vertical'
    shorts['scenes'] = selected
    return shorts
