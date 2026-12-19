"""YouTube Kids Metadata, Compliance Checklist & Publishing Packager."""
import json
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, SKILL_ROOT)
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'series-manager'))
from series_manager import load_series_db  # noqa: E402


def build_youtube_metadata(story, license_report, outputs):
    db = load_series_db()
    series_info = (db.get('series') or {}).get(story.get('series_id', ''), {})
    playlist_name = series_info.get('title_ar', 'حكايات الصغار التربوية')
    age_label = 'من 3 إلى 6 سنوات' if story.get('age_group') == '3-6' else 'من 7 إلى 10 سنوات'
    chars_used = story.get('cast_bible_ids', [])

    title_full = f"{story['title']} | قصة تربوية للأطفال عن {story['moral'].split()[0]} ({playlist_name})"
    title_shorts = f"{story['title']} ✨ #قصص_أطفال #Shorts"

    desc_full = (
        f"قصة عربية تربوية جديدة للأطفال ({age_label}): «{story['title']}»\n\n"
        f"الرسالة التربوية: {story['moral']}\n"
        f"السلسلة: {playlist_name} — الحلقة {story.get('episode_number', 1)}\n\n"
        f"أبطال الحكاية: {', '.join(chars_used)}\n"
        f"صُمّمت هذه الحلقة وفق مبادئ المحتوى الآمن للأطفال وبجودة رسوم متحركة ناعمة.\n"
        f"#قصص_أطفال #حكايات_قبل_النوم #تربية_الأطفال #كارتون_عربي #أرنوب"
    )
    keywords = [
        'قصص أطفال عربية', 'حكايات للأطفال', 'قصص تربوية قبل النوم',
        story['title'], story.get('moral', ''), playlist_name,
        'كارتون تعليمي للأطفال', 'أرنوب الصغير'
    ]

    commercial_ready = bool(license_report.get('commercial_publish_ready'))
    return {
        'story_id': story['id'],
        'age_group': age_label,
        'playlist_suggestion': playlist_name,
        'youtube_kids_compliance': {
            'made_for_kids': True,
            'warning': 'يجب ضبط خيار (نعم، الفيديو مخصّص للأطفال / Made for Kids) في استوديو يوتيوب التزاماً بقانون COPPA وسياسات يوتيوب؛ سيؤدي ذلك تلقائياً لتعطيل التعليقات والإشعارات والإعلانات المخصّصة، ولا يجوز تغييره للتحايل على الإعلانات.',
            'ai_disclosure': {
                'altered_or_synthetic_realistic_content': False,
                'note': 'الرسوم الكرتونية الخيالية ثنائية الأبعاد (SVG Cartoon) لا تستوجب بحد ذاتها تصنيف محتوى واقعي معدّل، مع مراجعة الإفصاح الاختياري لمسار التعليق الصوتي في حال تطلب سياسات المنصة ذلك.',
            },
        },
        'commercial_release_gate': {
            'commercial_publish_ready': commercial_ready,
            'blockers': license_report.get('blockers', []),
            'elevenlabs_tier': license_report.get('elevenlabs_subscription', {}),
        },
        'horizontal_youtube': {
            'title': title_full[:98],
            'description': desc_full,
            'resolution': '1920x1080',
            'file': outputs.get('horizontal_mp4', ''),
        },
        'vertical_shorts': {
            'title': title_shorts[:98],
            'description': f"{story['title']} — {story['moral']}\n#Shorts #قصص_أطفال #أرنوب",
            'resolution': '1080x1920',
            'file': outputs.get('vertical_mp4', ''),
        },
        'thumbnail': {
            'resolution': '1280x720',
            'file': outputs.get('thumbnail_png', ''),
        },
        'keywords': keywords,
    }


def build_publishing_checklist(metadata, qc_reports, license_report):
    items = [
        {
            'item': 'تحديد الفيديو على يوتيوب كـ Made for Kids',
            'required': True,
            'done': bool(metadata['youtube_kids_compliance']['made_for_kids']),
            'note': 'التزام إلزامي بسياسات يوتيوب للأطفال.',
        },
        {
            'item': 'فحص اشتراك ElevenLabs المدفوع للنشر التجاري',
            'required': True,
            'done': bool(license_report.get('commercial_publish_ready')),
            'note': '; '.join(license_report.get('blockers') or ['تمت الموافقة التجارية']),
        },
        {
            'item': 'تصدير النسخة الأفقية 1920×1080 والعمودية 1080×1920 (بإعادة توزيع العناصر لا بالقص)',
            'required': True,
            'done': bool(metadata['horizontal_youtube']['file'] and metadata['vertical_shorts']['file']),
            'note': 'إعادة توزيع مستقل للشخصيات والكاميرا والنصوص.',
        },
        {
            'item': 'الصورة المصغّرة الاحترافية Thumbnail (1280×720)',
            'required': True,
            'done': bool(metadata['thumbnail']['file']),
            'note': 'مراجعة وضوح العنوان وشخصيات الهوية البصرية.',
        },
        {
            'item': 'فحص الجودة التلقائي (عدم الصمت، تزامن الشفاه، حدود النصوص، عدم وجود وميض سريع)',
            'required': True,
            'done': all(r.get('passed') for r in qc_reports) if qc_reports else False,
            'note': f'{len(qc_reports)} تقارير فحص مرفقة.',
        },
        {
            'item': 'تضمين سجل التراخيص الكامل (Asset License Manifest)',
            'required': True,
            'done': bool(license_report.get('schema_valid')),
            'note': 'الخطوط + Remotion + الموسيقى البرمجية + المؤثرات + ElevenLabs.',
        },
    ]
    return {
        'checklist': items,
        'ready_for_upload': all(i['done'] for i in items),
        'ready_for_preview_review': all(i['done'] for i in items if 'ElevenLabs' not in i['item']),
    }
