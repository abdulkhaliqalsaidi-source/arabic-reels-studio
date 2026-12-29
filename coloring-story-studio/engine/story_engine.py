"""Offline-first Children's Story Creation Engine.

Supports all 12 story categories, 3 age groups (3-5, 6-8, 9-12), 6 writing styles,
4 narration styles, Arabic and English, and the strict 8-stage children's narrative arc.
Adapts vocabulary, sentence length, narrative depth, and visual density per age group.
Never makes implicit network or paid LLM calls.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from allskill_core.errors import ValidationError

from .character_bible import CharacterBible
from .models import (
    AGE_GROUPS,
    STORY_CATEGORIES,
    STORY_STAGES,
    StoryConfig,
    StoryDraft,
    StoryPage,
)


# Category blueprints providing coherent default locations, goals, lessons,
# progressive environments, actions, and visual props across the 8 narrative stages.
_CATEGORY_BLUEPRINTS: Dict[str, Dict[str, Any]] = {
    "adventure": {
        "loc_ar": "غابة الفوانيس المضيئة",
        "loc_en": "Lantern Whisper Forest",
        "obj_ar": "العثور على الخريطة المفقودة والوصول إلى قمة التل المشمس",
        "obj_en": "find the lost map and reach the Sunny Hilltop",
        "edu_ar": "التخطيط الهادئ والملاحظة الدقيقة يساعداننا في حل المشكلات",
        "edu_en": "Calm planning and careful observation help solve big puzzles",
        "moral_ar": "الشجاعة الحقيقية تبدأ بخطوة صغيرة والتعاون يصنع النجاح",
        "moral_en": "True courage begins with one small step and teamwork brings success",
        "envs": ["village", "forest", "river_bridge", "forest", "mountain", "river_bridge", "meadow", "village"],
        "props": [
            ["sun", "tree", "house"],
            ["backpack", "compass", "flower"],
            ["map_scroll", "lantern", "bird"],
            ["bridge", "stepping_stones", "cloud"],
            ["telescope", "butterfly", "mushroom"],
            ["treasure_chest", "lantern", "star"],
            ["rainbow", "flower", "butterfly"],
            ["banner", "star", "gift_box"],
        ],
    },
    "animals": {
        "loc_ar": "مرج الأصدقاء الأخضر",
        "loc_en": "Green Meadow Village",
        "obj_ar": "مساعدة العصفور الصغير على العودة إلى عشه الآمن",
        "obj_en": "help the little songbird return safely to its nest",
        "edu_ar": "التعرف على طباع الحيوانات ومساكنها في الطبيعة",
        "edu_en": "Learning how animals live and care for one another in nature",
        "moral_ar": "الرفق بالحيوان ومساعدة الضعيف يملآن القلب فرحاً",
        "moral_en": "Kindness to animals and helping small friends fills the heart with joy",
        "envs": ["meadow", "forest", "garden", "river_bridge", "forest", "meadow", "garden", "meadow"],
        "props": [
            ["sun", "flower", "tree"],
            ["carrot", "basket", "butterfly"],
            ["bird", "nest", "tree"],
            ["stepping_stones", "cloud", "flower"],
            ["magnifying_glass", "mushroom", "butterfly"],
            ["nest", "bird", "sun"],
            ["rainbow", "flower", "basket"],
            ["star", "heart", "tree"],
        ],
    },
    "fantasy": {
        "loc_ar": "حديقة النجوم الساحرة",
        "loc_en": "Starlight Wonder Garden",
        "obj_ar": "إعادة بريق النجمة الساقطة إلى سماء المساء",
        "obj_en": "return the fallen wishing star to the evening sky",
        "edu_ar": "الخيال المنظم يفتح أبواب الإبداع والابتكار",
        "edu_en": "Creative imagination opens doors to new ideas and wonder",
        "moral_ar": "عندما نشارك نورنا مع الآخرين يصبح العالم أجمل",
        "moral_en": "When we share our light with others, the whole world shines brighter",
        "envs": ["garden", "magical_castle", "forest", "river_bridge", "magical_castle", "mountain", "garden", "magical_castle"],
        "props": [
            ["moon", "star", "flower"],
            ["lantern", "butterfly", "star"],
            ["star", "cloud", "flower"],
            ["bridge", "lantern", "cloud"],
            ["compass", "star", "mushroom"],
            ["rainbow", "star", "lantern"],
            ["moon", "star", "butterfly"],
            ["crown", "star", "flower"],
        ],
    },
    "educational": {
        "loc_ar": "مرسم الأشكال والأرقام",
        "loc_en": "Bright Discovery Classroom",
        "obj_ar": "جمع الأشكال الهندسية والأرقام لبناء جسر المدرسة الصغير",
        "obj_en": "match shapes and numbers to build the classroom garden bridge",
        "edu_ar": "العدّ والترتيب والتصنيف مهارات ممتعة في حياتنا اليومية",
        "edu_en": "Counting, sorting, and measuring make everyday tasks fun",
        "moral_ar": "التعلم بالمحاولة والتجربة يجعل كل صعب سهلاً",
        "moral_en": "Learning through curiosity and practice turns hard things into fun",
        "envs": ["classroom", "library", "garden", "classroom", "laboratory", "garden", "classroom", "library"],
        "props": [
            ["book", "sun", "apple"],
            ["pencil", "book", "star"],
            ["compass", "ruler", "book"],
            ["blocks", "magnifying_glass", "cloud"],
            ["telescope", "book", "star"],
            ["bridge", "blocks", "sun"],
            ["banner", "book", "star"],
            ["gift_box", "apple", "star"],
        ],
    },
    "moral_values": {
        "loc_ar": "الحيّ الهادئ الجميل",
        "loc_en": "Sunny Neighbor Lane",
        "obj_ar": "إعادة الأمانة الضائعة إلى صاحبها بصدق وأمانة",
        "obj_en": "return a lost keepsake honestly to its rightful owner",
        "edu_ar": "اتخاذ القرار الصحيح حتى حين لا يرانا أحد",
        "edu_en": "Making honest choices even when nobody is watching",
        "moral_ar": "الصدق والأمانة هما أثمن كنز يحمله الإنسان",
        "moral_en": "Honesty and trustworthiness are the brightest treasures we can hold",
        "envs": ["village", "market", "garden", "village", "library", "market", "village", "garden"],
        "props": [
            ["sun", "house", "tree"],
            ["basket", "flower", "bird"],
            ["gift_box", "compass", "flower"],
            ["cloud", "lantern", "house"],
            ["magnifying_glass", "book", "star"],
            ["gift_box", "sun", "heart"],
            ["rainbow", "flower", "house"],
            ["star", "heart", "sun"],
        ],
    },
    "friendship_cooperation": {
        "loc_ar": "حديقة الأصدقاء المشتركة",
        "loc_en": "Harmony Park",
        "obj_ar": "تنظيم حديقة اللعب وتشييد بيت الشجرة معاً",
        "obj_en": "plant a shared garden and build a cozy treehouse together",
        "edu_ar": "توزيع الأدوار والاستماع للآخرين يضاعف الإنجاز",
        "edu_en": "Sharing roles and listening to friends makes teamwork joyful",
        "moral_ar": "يدٌ واحدة لا تصفّق، وبالتعاون ننجز المستحيل",
        "moral_en": "Together we can build wonderful things no one could build alone",
        "envs": ["garden", "meadow", "forest", "garden", "river_bridge", "garden", "meadow", "garden"],
        "props": [
            ["tree", "sun", "flower"],
            ["basket", "watering_can", "flower"],
            ["kite", "tree", "cloud"],
            ["blocks", "cloud", "basket"],
            ["watering_can", "butterfly", "flower"],
            ["house", "tree", "sun"],
            ["rainbow", "kite", "flower"],
            ["heart", "star", "banner"],
        ],
    },
    "nature_environment": {
        "loc_ar": "وادي النهر النقي",
        "loc_en": "Clear River Valley",
        "obj_ar": "تنظيف ضفة النهر وزراعة شتلات جديدة لتزدهر الطبيعة",
        "obj_en": "clean the riverbank and plant new saplings for wildlife",
        "edu_ar": "الحفاظ على الماء والأشجار يحمي كوكبنا وجميع الكائنات",
        "edu_en": "Protecting water and planting trees keeps Earth healthy for all creatures",
        "moral_ar": "الطبيعة بيتنا الكبير، ورعايتها واجب لطيف علينا جميعاً",
        "moral_en": "Nature is our shared home, and caring for it is everyone's joyful duty",
        "envs": ["river_bridge", "meadow", "forest", "river_bridge", "garden", "meadow", "river_bridge", "forest"],
        "props": [
            ["sun", "tree", "bird"],
            ["watering_can", "flower", "butterfly"],
            ["boat", "cloud", "tree"],
            ["basket", "stepping_stones", "cloud"],
            ["magnifying_glass", "flower", "mushroom"],
            ["watering_can", "tree", "sun"],
            ["rainbow", "bird", "butterfly"],
            ["heart", "tree", "sun"],
        ],
    },
    "historical_cultural": {
        "loc_ar": "المدينة التراثية القديمة",
        "loc_en": "Old Heritage Quarter",
        "obj_ar": "استكشاف حكاية البوابة التاريخية والفانوس الحرفي القديم",
        "obj_en": "discover the story behind the historic courtyard gate and artisan lantern",
        "edu_ar": "احترام التراث والحرف اليدوية يربط الحاضر بحكمة الأجداد",
        "edu_en": "Appreciating heritage crafts connects today with the wisdom of ancestors",
        "moral_ar": "معرفة تاريخنا وثقافتنا تمنحنا فخراً ووعياً وتقديراً للآخرين",
        "moral_en": "Knowing our heritage builds pride, gratitude, and respect for every culture",
        "envs": ["ancient_city", "market", "library", "ancient_city", "library", "ancient_city", "village", "ancient_city"],
        "props": [
            ["lantern", "sun", "archway"],
            ["book", "lantern", "basket"],
            ["map_scroll", "book", "compass"],
            ["lantern", "cloud", "archway"],
            ["magnifying_glass", "map_scroll", "book"],
            ["lantern", "star", "archway"],
            ["banner", "flower", "sun"],
            ["book", "star", "lantern"],
        ],
    },
    "bedtime": {
        "loc_ar": "غرفة القمر الهادئة",
        "loc_en": "Moonbeam Cozy Bedroom",
        "obj_ar": "جمع همسات النجوم والاستعداد لنوم هادئ وأحلام سعيدة",
        "obj_en": "gather gentle star wishes and settle in for peaceful dreams",
        "edu_ar": "روتين المساء الهادئ يساعد الجسم والعقل على الراحة",
        "edu_en": "A calm bedtime routine helps body and mind rest happily",
        "moral_ar": "الامتنان في نهاية اليوم يجلب السكينة وأحلاماً مطمئنة",
        "moral_en": "Ending each day with gratitude brings peace and sweet dreams",
        "envs": ["home_bedroom", "garden", "meadow", "home_bedroom", "space", "home_bedroom", "home_bedroom", "home_bedroom"],
        "props": [
            ["moon", "star", "cloud"],
            ["lantern", "star", "flower"],
            ["cloud", "moon", "butterfly"],
            ["book", "lantern", "cloud"],
            ["moon", "star", "telescope"],
            ["book", "moon", "star"],
            ["star", "cloud", "heart"],
            ["moon", "star", "heart"],
        ],
    },
    "science_discovery": {
        "loc_ar": "مرصد الاكتشاف الصغير",
        "loc_en": "Little Explorer Observatory",
        "obj_ar": "اكتشاف سرّ ألوان قوس قزح وحركة الغيوم والنجوم",
        "obj_en": "discover how sunlight creates rainbows and how clouds travel across the sky",
        "edu_ar": "الملاحظة وطرح الأسئلة والتجربة هي خطوات المنهج العلمي الممتع",
        "edu_en": "Observing, asking questions, and testing ideas are the joyful steps of science",
        "moral_ar": "الفضول العلمي يقودنا لفهم عجائب الكون بعيون متأملة",
        "moral_en": "Curiosity helps us understand the wonders of our universe",
        "envs": ["laboratory", "garden", "mountain", "laboratory", "space", "meadow", "laboratory", "garden"],
        "props": [
            ["telescope", "book", "sun"],
            ["magnifying_glass", "flower", "butterfly"],
            ["cloud", "sun", "rainbow"],
            ["book", "compass", "cloud"],
            ["telescope", "star", "moon"],
            ["rainbow", "sun", "butterfly"],
            ["star", "book", "telescope"],
            ["sun", "star", "flower"],
        ],
    },
    "religious_cultural": {
        "loc_ar": "ساحة الفناء المضيء والحديقة الهادئة",
        "loc_en": "Peaceful Courtyard Garden",
        "obj_ar": "نشر البهجة ومساعدة الجيران وتعلم قيمة الشكر والرحمة",
        "obj_en": "share kindness with neighbors and practice gratitude, honesty, and mercy",
        "edu_ar": "القيم الروحية والآداب اليومية الجميلة مثل الشكر والرفق وإفشاء السلام",
        "edu_en": "Practicing daily kindness, gratitude, respect for elders, and caring for neighbors",
        "moral_ar": "الشكر والرحمة واللطف مع الجميع تنير القلوب وتبارك أيامنا",
        "moral_en": "Gratitude, mercy, and gentleness brighten every heart and community",
        "envs": ["ancient_city", "garden", "village", "market", "garden", "village", "ancient_city", "garden"],
        "props": [
            ["lantern", "moon", "star"],
            ["flower", "bird", "sun"],
            ["basket", "gift_box", "lantern"],
            ["cloud", "lantern", "tree"],
            ["book", "lantern", "flower"],
            ["gift_box", "heart", "sun"],
            ["lantern", "star", "archway"],
            ["heart", "star", "moon"],
        ],
    },
    "custom": {
        "loc_ar": "عالم الحكاية السعيد",
        "loc_en": "Storybook Wonder Valley",
        "obj_ar": "عيش تجربة جميلة واكتشاف معنى جديد في كل صفحة",
        "obj_en": "go on a joyful journey and discover something wonderful on every page",
        "edu_ar": "التفكير الإيجابي والإبداع يمنحان كل قصة سحراً خاصاً",
        "edu_en": "Positive thinking and creativity make every story special",
        "moral_ar": "كل يوم هو فرصة جميلة للتعلم واللطف والمشاركة",
        "moral_en": "Every day is a wonderful chance to learn, be kind, and share",
        "envs": ["meadow", "garden", "forest", "river_bridge", "mountain", "meadow", "village", "garden"],
        "props": [
            ["sun", "flower", "tree"],
            ["backpack", "star", "butterfly"],
            ["lantern", "book", "bird"],
            ["bridge", "cloud", "stepping_stones"],
            ["compass", "star", "flower"],
            ["rainbow", "sun", "butterfly"],
            ["banner", "flower", "star"],
            ["heart", "star", "sun"],
        ],
    },
}

_STAGE_ACTIONS = {
    "introduction": ("waving", "happy"),
    "character_introduction": ("standing", "curious"),
    "main_event": ("walking", "curious"),
    "challenge": ("thinking", "worried"),
    "discovery_exploration": ("discovering", "surprised"),
    "resolution": ("pointing", "determined"),
    "positive_conclusion": ("celebrating", "proud"),
    "moral_takeaway": ("hugging", "happy"),
}

_STAGE_HEADINGS_AR = {
    "introduction": "بداية الحكاية",
    "character_introduction": "أبطال القصة",
    "main_event": "انطلاق المغامرة",
    "challenge": "التحدي الصغير",
    "discovery_exploration": "لحظة الاكتشاف",
    "resolution": "الحلّ الذكي",
    "positive_conclusion": "فرحة النجاح",
    "moral_takeaway": "الحكمة الجميلة",
}

_STAGE_HEADINGS_EN = {
    "introduction": "Once Upon a Bright Day",
    "character_introduction": "Meet Our Friends",
    "main_event": "The Journey Begins",
    "challenge": "A Tricky Puzzle",
    "discovery_exploration": "A Wonderful Discovery",
    "resolution": "Working It Out",
    "positive_conclusion": "Time to Celebrate",
    "moral_takeaway": "What We Learned",
}


def _stage_sequence_for_pages(page_count: int) -> List[str]:
    """Map any requested page_count (4..32) faithfully across the 8 narrative stages."""
    if page_count == 8:
        return list(STORY_STAGES)
    if page_count < 8:
        # Preserve start, hero intro, challenge, discovery/resolution, ending/moral cleanly.
        picks_by_len = {
            4: ["introduction", "challenge", "resolution", "moral_takeaway"],
            5: ["introduction", "main_event", "challenge", "resolution", "moral_takeaway"],
            6: ["introduction", "character_introduction", "main_event", "challenge", "resolution", "moral_takeaway"],
            7: [
                "introduction",
                "character_introduction",
                "main_event",
                "challenge",
                "discovery_exploration",
                "resolution",
                "moral_takeaway",
            ],
        }
        return picks_by_len[page_count]
    # For > 8 pages, distribute extra exploration/event scenes in the middle so every page advances the plot.
    extra = page_count - 8
    middle_stages = ["main_event", "discovery_exploration", "challenge", "discovery_exploration"]
    result = ["introduction", "character_introduction", "main_event"]
    for i in range(extra):
        result.append(middle_stages[i % len(middle_stages)])
    result.extend(["challenge", "discovery_exploration", "resolution", "positive_conclusion", "moral_takeaway"])
    return result[:page_count]


def _style_flourish(text: str, language: str, writing_style: str, narration_style: str, age_group: str, page_num: int) -> str:
    """Adapt sentence cadence to writing_style and narration_style without adding filler."""
    out = text.strip()
    if narration_style == "interactive_questions":
        if language == "ar":
            q = (
                "هل يمكنك تلوين هذا المشهد بأجمل ألوانك؟"
                if age_group == "3-5"
                else "ماذا تعتقد أن يفعل الأصدقاء في الخطوة التالية؟"
            )
            if page_num % 2 == 1 and "?" not in out and "؟" not in out:
                out = f"{out} {q}"
        else:
            q = (
                "What colors will you pick for this scene?"
                if age_group == "3-5"
                else "What do you think our friends should try next?"
            )
            if page_num % 2 == 1 and "?" not in out:
                out = f"{out} {q}"
    elif writing_style == "rhyming":
        if language == "ar" and page_num % 2 == 0 and not out.endswith("؟"):
            out = f"{out} بخطوةٍ جميلة وابتسامةٍ نبيلة."
        elif language == "en" and page_num % 2 == 0 and not out.endswith("?"):
            out = f"{out} Step by step, bright and true, a joyful wonder came to view!"
    return out


def _compose_ar_page_text(
    stage: str,
    age_group: str,
    hero: str,
    friend: Optional[str],
    location: str,
    objective: str,
    edu: str,
    moral: str,
    extra_index: int = 0,
    friend_is_female: bool = False,
) -> str:
    companion_word = "وصديقته" if friend_is_female else "وصديقه"
    duo = f"{hero} {companion_word} {friend}" if friend else hero
    if age_group == "3-5":
        templates = {
            "introduction": f"في صباحٍ مشرقٍ جميل، استيقظ {hero} في {location}.",
            "character_introduction": f"ابتسم {duo} واستعدّا ليومٍ مليءٍ باللعب والبهجة.",
            "main_event": f"بدأ {duo} الرحلة بهدوء لـ{objective}.",
            "challenge": f"فجأةً، ظهرت عقبةٌ صغيرةٌ في الطريق وتوقف {hero} ليفكّر.",
            "discovery_exploration": f"نظر {duo} حولهما بعناية، فوجدا إشارةً لطيفةً تفتح الطريق!",
            "resolution": f"تعاون {duo} بلطفٍ ونجحا معاً في تجاوز العقبة بسهولة.",
            "positive_conclusion": f"ضحك {duo} بفرحٍ كبيرٍ بعدما تحقق الهدف الجميل.",
            "moral_takeaway": f"تعلّم {hero} اليوم درساً رائعاً: {moral}.",
        }
        return templates[stage]

    if age_group == "6-8":
        templates = {
            "introduction": (
                f"في يومٍ صافٍ يملؤه النسيم اللطيف، أشرقت الشمس فوق {location}. "
                f"كان المكان هادئاً ومليئاً بالتفاصيل الجميلة التي تنتظر من يكتشفها."
            ),
            "character_introduction": (
                f"خرج {duo} بابتسامةٍ مشرقة وحقيبةٍ صغيرةٍ مرتبة. "
                f"كان كلٌّ منهما متحمساً للتعاون وبدء يومٍ جديدٍ مليءٍ بالتجارب المفيدة."
            ),
            "main_event": (
                f"قرّر {duo} أن يتجهّا نحو الهدف الواضح: {objective}. "
                + (
                    "وفي الطريق، توقفا لتأمل علامةٍ جديدةٍ تقرّبهما خطوةً أخرى من وجهتهما."
                    if extra_index > 0
                    else "وسارا معاً بخطواتٍ واثقة، يراقبان كل ما حولهما بفضولٍ جميل."
                )
            ),
            "challenge": (
                f"عند منتصف الطريق، واجه {duo} تحدياً غير متوقع جعل العبور صعباً في البداية. "
                f"بدلاً من القلق، أخذ {hero} نفساً عميقاً وقال: لنفكّر معاً بهدوء."
            ),
            "discovery_exploration": (
                f"بدأ {duo} باستكشاف المكان بدقة ولاحظا تفصيلاً صغيراً لم ينتبها إليه من قبل. "
                f"ومع التركيز، أدركا كيف يمكن أن يكون {edu}."
            ),
            "resolution": (
                f"تبادل {duo} الأفكار، ثم عملا يداً بيد لتنفيذ الخطة خطوةً بعد خطوة. "
                f"وسرعان ما تفتّح الطريق أمامهما بنجاحٍ مبهج!"
            ),
            "positive_conclusion": (
                f"امتلأ {location} بالضحكات الدافئة والفخر بما أنجزه {duo}. "
                f"لقد تحوّل التحدي الصغير إلى ذكرى جميلة لن ينساها الأصدقاء."
            ),
            "moral_takeaway": (
                f"في ختام اليوم، تذكّر {duo} أجمل ما تعلماه: {moral}. "
                f"وعادا إلى البيت بقلبٍ سعيدٍ وممتن."
            ),
        }
        return templates[stage]

    # 9-12 years: richer vocabulary and thoughtful narrative detail.
    templates = {
        "introduction": (
            f"على أطراف {location}، حيث تتقاطع المسارات المشمسة مع حكايات المكان القديمة، بدأ صباحٌ مختلفٌ عن كل صباح. "
            f"كان الهواء نقياً، وكانت كل زاويةٍ تبدو وكأنها تخفي لغزاً لطيفاً ينتظر عقلاً منتبهاً."
        ),
        "character_introduction": (
            f"استعدّ {duo} للانطلاق وهما يحملان روح الفضول والنظام. "
            f"كان {hero} معروفاً بدقة ملاحظته وقلبه الطيب"
            + (f"، بينما أضاف {friend} بخفّته وتشجيعه طاقةً إيجابيةً رائعة للفريق." if friend else ".")
        ),
        "main_event": (
            f"وضع {duo} هدفاً واضحاً أمامهما: {objective}. "
            f"ومع كل محطةٍ يمرّان بها، كانا يدوّنان ملاحظاتهما ويتأملان التفاصيل الصغيرة التي تربط أجزاء الحكاية معاً."
        ),
        "challenge": (
            f"لم تخلُ الرحلة من اختبارٍ حقيقي؛ فقد توقف المسار فجأةً أمام عقبةٍ تتطلب صبراً وذكاءً لا تسرّعاً. "
            f"تأمّل {hero} الموقف بهدوء، وتذكّر أن أصعب المشكلات تنقسم إلى خطواتٍ صغيرةٍ قابلةٍ للحل."
        ),
        "discovery_exploration": (
            f"بالبحث الدقيق والمناقشة المتأنية، اكتشف {duo} العلاقة الخفية بين العناصر المحيطة بهما. "
            f"حينها أدركا بوضوحٍ أن {edu}، وأن لكل تفصيلٍ دوراً مهماً في الصورة الكبرى."
        ),
        "resolution": (
            f"طبّق {duo} فكرتهما بتعاونٍ منظم، فأتمّ كلٌّ منهما مهمته بإتقانٍ وانسجام. "
            f"تلاشى التحدي تدريجياً، وظهرت النتيجة الرائعة ثمرةً للصبر والعمل المشترك."
        ),
        "positive_conclusion": (
            f"عمّت السعادة أرجاء {location}، وشعر {duo} بفخرٍ عميق لا بسبب الوصول فحسب، "
            f"بل لأنهما أتقنا المحاولة واحترما بعضهما في كل خطوة."
        ),
        "moral_takeaway": (
            f"ومع غروب الشمس الهادئ، لخّص {duo} خلاصة رحلتهما بكلماتٍ ستبقى معهما دائماً: {moral}. "
            f"فالمغامرة الحقيقية هي ما يزرع فينا حكمةً تدوم."
        ),
    }
    return templates[stage]


def _compose_en_page_text(
    stage: str,
    age_group: str,
    hero: str,
    friend: Optional[str],
    location: str,
    objective: str,
    edu: str,
    moral: str,
    extra_index: int = 0,
) -> str:
    duo = f"{hero} and {friend}" if friend else hero
    pronoun = "they" if friend else hero
    if age_group == "3-5":
        templates = {
            "introduction": f"One sunny morning, {hero} woke up in {location}.",
            "character_introduction": f"{duo} smiled wide and got ready for a happy day!",
            "main_event": f"{duo} set off together to {objective}.",
            "challenge": f"Oh no! A little bump blocked the path, so {hero} paused to think.",
            "discovery_exploration": f"{duo} looked closely and spotted a bright clue right ahead!",
            "resolution": f"Working side by side, {duo} solved the puzzle with ease.",
            "positive_conclusion": f"Hooray! {duo} cheered together under the bright sky.",
            "moral_takeaway": f"Today {hero} learned something sweet: {moral}.",
        }
        return templates[stage]

    if age_group == "6-8":
        templates = {
            "introduction": (
                f"On a clear, golden morning, warm sunlight poured across {location}. "
                f"Everything felt fresh and full of gentle wonders waiting to be explored."
            ),
            "character_introduction": (
                f"{duo} stepped outside with bright smiles and packed everything neatly for the day. "
                f"Ready to listen and help, {pronoun} looked forward to an exciting new adventure."
            ),
            "main_event": (
                f"{duo} shared one clear mission: to {objective}. "
                + (
                    f"Along the next bend, {pronoun} spotted a brand-new trail marker leading forward."
                    if extra_index > 0
                    else f"With steady steps, {pronoun} followed the winding path and noticed every clue."
                )
            ),
            "challenge": (
                f"Halfway there, an unexpected obstacle stopped {duo} in their tracks. "
                f"Instead of giving up, {hero} took a calm breath and suggested thinking carefully together."
            ),
            "discovery_exploration": (
                f"Looking closely at their surroundings, {duo} discovered a clever detail hidden in plain sight. "
                f"Right away, {pronoun} saw how {edu.lower()}."
            ),
            "resolution": (
                f"{duo} shared ideas and worked hand in hand, step by step. "
                f"Before long, the tricky problem opened into a clear and joyful solution!"
            ),
            "positive_conclusion": (
                f"Warm laughter echoed across {location} as {duo} celebrated what {pronoun} accomplished. "
                f"Every effort had turned into a proud memory to keep."
            ),
            "moral_takeaway": (
                f"At the end of the day, {duo} smiled and remembered the finest lesson of all: {moral}."
            ),
        }
        return templates[stage]

    templates = {
        "introduction": (
            f"At the edge of {location}, morning light traced crisp patterns across the winding paths. "
            f"It was the kind of clear day when curious minds notice small details everyone else rushes past."
        ),
        "character_introduction": (
            f"{duo} prepared thoughtfully for the outing, bringing patience, curiosity, and careful observation. "
            f"{hero} loved asking thoughtful questions"
            + (f", while {friend} always brought encouraging ideas and steady teamwork." if friend else ".")
        ),
        "main_event": (
            f"With determination, {duo} set out to {objective}. "
            f"At each landmark, {pronoun} paused to compare clues and see how each piece fit the larger puzzle."
        ),
        "challenge": (
            f"Suddenly, the route met a genuine challenge that could not be solved by hurrying. "
            f"{hero} studied the problem calmly, knowing that big obstacles shrink when broken into smaller steps."
        ),
        "discovery_exploration": (
            f"By examining every detail and testing a thoughtful hypothesis, {duo} uncovered the missing link. "
            f"The discovery proved that {edu.lower()}."
        ),
        "resolution": (
            f"{duo} divided the steps cleanly and put their plan into action with focus and care. "
            f"Smoothly and surely, the challenge gave way to a well-earned breakthrough."
        ),
        "positive_conclusion": (
            f"Across {location}, a quiet sense of accomplishment glowed around {duo}. "
            f"The real triumph was not only reaching the goal, but growing wiser along the journey."
        ),
        "moral_takeaway": (
            f"As the afternoon light softened, {duo} carried home a lasting takeaway: {moral}."
        ),
    }
    return templates[stage]


class StoryEngine:
    """Generates structured, age-appropriate, coherent stories offline (or via optional LLM provider)."""

    def generate(
        self,
        config: StoryConfig,
        bible: CharacterBible,
        default_template: str = "text_below",
    ) -> StoryDraft:
        errors = config.validate()
        if errors:
            raise ValidationError("Invalid story config: " + "; ".join(errors))
        if not bible.characters:
            raise ValidationError("CharacterBible must contain at least one character before generating a story")

        bp = _CATEGORY_BLUEPRINTS.get(config.category, _CATEGORY_BLUEPRINTS["custom"])
        lang = config.language
        age_spec = AGE_GROUPS[config.age_group]
        max_objs = int(age_spec["max_scene_objects"])

        char_list = list(bible.characters.values())
        hero = char_list[0]
        friend = char_list[1] if len(char_list) > 1 else None
        all_char_ids = [c.character_id for c in char_list]

        location = config.location.strip() or (bp["loc_ar"] if lang == "ar" else bp["loc_en"])
        objective = config.main_objective.strip() or (bp["obj_ar"] if lang == "ar" else bp["obj_en"])
        edu = config.educational_message.strip() or (bp["edu_ar"] if lang == "ar" else bp["edu_en"])
        moral = config.moral_lesson.strip() or (bp["moral_ar"] if lang == "ar" else bp["moral_en"])

        # Custom user-defined pages take precedence when supplied.
        if config.custom_story_pages:
            stages = _stage_sequence_for_pages(max(4, min(32, len(config.custom_story_pages))))
            pages: List[StoryPage] = []
            for idx, raw in enumerate(config.custom_story_pages):
                stage = stages[idx] if idx < len(stages) else "discovery_exploration"
                action, emotion = _STAGE_ACTIONS[stage]
                env = str(raw.get("environment") or bp["envs"][idx % len(bp["envs"])])
                chars_in = [str(c) for c in (raw.get("characters") or []) if str(c) in bible.characters]
                if not chars_in:
                    chars_in = [hero.character_id] if idx == 0 else all_char_ids[:2]
                objs = [str(o) for o in (raw.get("objects") or bp["props"][idx % len(bp["props"])])][:max_objs]
                heading = str(
                    raw.get("title")
                    or (_STAGE_HEADINGS_AR[stage] if lang == "ar" else _STAGE_HEADINGS_EN[stage])
                )
                text = str(raw.get("text") or "").strip()
                scene_summary = str(raw.get("scene_hint") or f"{', '.join(chars_in)} {action} in {env}: {text[:120]}")
                pages.append(
                    StoryPage(
                        page_number=idx + 1,
                        stage=stage,
                        heading=heading,
                        text=text,
                        scene_summary=scene_summary,
                        characters_appearing=chars_in,
                        environment=env,
                        main_action=str(raw.get("action") or action),
                        emotion=emotion,
                        important_objects=objs,
                        template=default_template,
                    )
                )
        else:
            stages = _stage_sequence_for_pages(config.page_count)
            stage_seen: Dict[str, int] = {}
            pages = []
            for idx, stage in enumerate(stages):
                extra_i = stage_seen.get(stage, 0)
                stage_seen[stage] = extra_i + 1
                action, emotion = _STAGE_ACTIONS[stage]
                stage_idx = STORY_STAGES.index(stage)
                env = bp["envs"][(stage_idx + extra_i) % len(bp["envs"])]
                base_props = list(bp["props"][(stage_idx + extra_i) % len(bp["props"])])[:max_objs]

                # Vary characters appearing across pages naturally while keeping hero central.
                if stage == "introduction":
                    chars_in = [hero.character_id]
                elif stage in ("character_introduction", "resolution", "positive_conclusion", "moral_takeaway"):
                    chars_in = all_char_ids[: min(3, len(all_char_ids))]
                elif friend:
                    chars_in = [hero.character_id, friend.character_id]
                else:
                    chars_in = [hero.character_id]

                if lang == "ar":
                    raw_text = _compose_ar_page_text(
                        stage,
                        config.age_group,
                        hero.name,
                        friend.name if friend else None,
                        location,
                        objective,
                        edu,
                        moral,
                        extra_index=extra_i,
                        friend_is_female=bool(friend and (friend.species or "").lower() in ("girl", "owl", "turtle")),
                    )
                    heading = _STAGE_HEADINGS_AR[stage]
                else:
                    raw_text = _compose_en_page_text(
                        stage,
                        config.age_group,
                        hero.name,
                        friend.name if friend else None,
                        location,
                        objective,
                        edu,
                        moral,
                        extra_index=extra_i,
                    )
                    heading = _STAGE_HEADINGS_EN[stage]

                text = _style_flourish(
                    raw_text, lang, config.writing_style, config.narration_style, config.age_group, idx + 1
                )
                char_names = ", ".join(bible.characters[c].name for c in chars_in)
                scene_summary = (
                    f"Page {idx + 1} ({stage}): {char_names} {action} in {env} ({location}) "
                    f"with {', '.join(base_props)}; mood is {emotion}."
                )
                pages.append(
                    StoryPage(
                        page_number=idx + 1,
                        stage=stage,
                        heading=heading,
                        text=text,
                        scene_summary=scene_summary,
                        characters_appearing=chars_in,
                        environment=env,
                        main_action=action,
                        emotion=emotion,
                        important_objects=base_props,
                        template=default_template,
                    )
                )

        if lang == "ar":
            subtitle = config.subtitle.strip() or f"كتاب قصة وتلوين للأطفال • {AGE_GROUPS[config.age_group]['label_ar']}"
            intro_text = (
                f"أهلاً بكم يا أصدقاء في حكاية «{config.title}»!\n"
                f"جهّزوا ألوانكم الجميلة لنرافق {hero.name} في رحلة ممتعة داخل {location}، "
                f"حيث نلون كل مشهد ونعيش تفاصيل القصة صفحةً بعد صفحة."
            )
            closing_text = (
                f"أحسنت يا فناننا الصغير!\n"
                f"لقد أتممت تلوين قصة «{config.title}» وأضفت إليها لمستك الإبداعية الجميلة.\n"
                f"الحكمة التي نأخذها معنا اليوم: {moral}."
            )
        else:
            subtitle = config.subtitle.strip() or f"Children's Coloring Storybook • {AGE_GROUPS[config.age_group]['label_en']}"
            intro_text = (
                f"Welcome, young artist, to \"{config.title}\"!\n"
                f"Grab your favorite crayons and join {hero.name} in {location} "
                f"as you bring every page of this story to life with color."
            )
            closing_text = (
                f"Wonderful work, young artist!\n"
                f"You finished coloring \"{config.title}\" and made every scene uniquely yours.\n"
                f"Remember today's takeaway: {moral}."
            )

        draft = StoryDraft(
            title=config.title.strip(),
            subtitle=subtitle,
            language=lang,
            age_group=config.age_group,
            category=config.category,
            introduction_text=intro_text,
            closing_text=closing_text,
            moral_takeaway=moral,
            educational_takeaway=edu,
            pages=pages,
            approved=False,
        )
        draft_errors = draft.validate()
        if draft_errors:
            raise ValidationError("Generated story failed validation: " + "; ".join(draft_errors))
        return draft
