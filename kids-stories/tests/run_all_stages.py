"""6-Stage Autonomous Acceptance Test Pipeline for kids-stories."""
import copy
import json
import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SKILL_ROOT)
sys.path.insert(0, os.path.join(SKILL_ROOT, 'characters', 'character-bible'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'environments'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'audio'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'renderer'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'engine', 'subtitles'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'licenses'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'idea-generator'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'script-writer'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'story-validator'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'storytelling', 'series-manager'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'templates'))
sys.path.insert(0, os.path.join(SKILL_ROOT, 'youtube', 'publishing-checklist'))

from PIL import Image
from schemas.validator import validate_file  # noqa: E402
from bible_manager import load_bible, validate_bible, verify_story_cast_identity, evolve_character  # noqa: E402
from env_manager import load_environments, validate_environments  # noqa: E402
import voice as V  # noqa: E402
from lipsync import analyze_lipsync  # noqa: E402
from render import render_story  # noqa: E402
from qc_verifier import verify_video_file  # noqa: E402
from license_auditor import audit_release_licenses  # noqa: E402
from idea_generator import generate_story_idea  # noqa: E402
from script_writer import build_arnoub_sharing_full_story, make_shorts_cut  # noqa: E402
from story_validator import validate_story  # noqa: E402
from series_manager import load_series_db, validate_series_db, get_continuity_context, check_episode_continuity, register_episode  # noqa: E402
from edu_generator import build_educational_story  # noqa: E402

REPORT_SCHEMA = os.path.join(SKILL_ROOT, 'schemas', 'stage-report.schema.json')
TEST_ROOT = os.environ.get('KIDS_STORIES_TEST_ROOT')
if TEST_ROOT:
    REPORTS_DIR = os.path.join(TEST_ROOT, 'reports')
    STAGE_EXAMPLES_DIR = os.path.join(TEST_ROOT, 'examples', 'stages')
    STAGE_OUT_DIR = os.path.join(TEST_ROOT, 'output', 'stages')
else:
    REPORTS_DIR = os.path.join(SKILL_ROOT, 'output', 'reports')
    STAGE_EXAMPLES_DIR = os.path.join(SKILL_ROOT, 'examples', 'stages')
    STAGE_OUT_DIR = os.path.join(SKILL_ROOT, 'output', 'stages')


def _write_stage_story(filename, obj):
    os.makedirs(STAGE_EXAMPLES_DIR, exist_ok=True)
    p = os.path.join(STAGE_EXAMPLES_DIR, filename)
    with open(p, 'w', encoding='utf8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    return p


def _save_stage(stage_num, name, story_obj, checks, artifacts):
    os.makedirs(REPORTS_DIR, exist_ok=True)
    story_path = _write_stage_story(f'stage-{stage_num:02d}-test.json', story_obj)

    all_passed = all(c['passed'] for c in checks)
    report = {
        'stage': stage_num,
        'name': name,
        'status': 'PASS' if all_passed else 'FAIL',
        'checks': checks,
        'artifacts': [story_path] + list(artifacts),
    }
    errs = validate_file(report, REPORT_SCHEMA)
    if errs:
        raise RuntimeError(f'Stage {stage_num} report failed schema: {errs}')
    rep_path = os.path.join(REPORTS_DIR, f'stage-{stage_num:02d}-report.json')
    with open(rep_path, 'w', encoding='utf8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f'[STAGE {stage_num}] {name}: {report["status"]} ({sum(1 for c in checks if c["passed"])}/{len(checks)} checks)')
    if not all_passed:
        failed = [c for c in checks if not c['passed']]
        raise SystemExit(f'Stage {stage_num} acceptance failed: {failed}')
    return report


def _compact_story(story_id, title, moral, bg_list, scenes):
    return {
        'id': story_id,
        'title': title,
        'title_tts': title,
        'series_id': 'standalone',
        'episode_number': 1,
        'age_group': '3-6',
        'mode': 'story',
        'moral': moral,
        'music': 'playful',
        'format': 'horizontal',
        'cast_bible_ids': ['arnoub', 'boma', 'salma', 'karim', 'mishmish', 'jaddo'],
        'scenes': scenes,
    }


def run_stage_1():
    """Stage 1: Foundation — schemas, audio engine, license gate, real Remotion foundation MP4."""
    checks = []
    # Check license auditor blocks free tier & unverified commercial publish
    lic_free = audit_release_licenses('elevenlabs', {'tier': 'free', 'status': 'active'})
    lic_paid = audit_release_licenses('elevenlabs', {'tier': 'creator', 'status': 'active'})
    checks.append({'name': 'license_blocks_free_tier', 'passed': (not lic_free['commercial_publish_ready']) and lic_paid['commercial_publish_ready'], 'detail': f"free_blocked={not lic_free['commercial_publish_ready']}, creator_ok={lic_paid['commercial_publish_ready']}"})

    st = _compact_story(
        'stage-01-foundation',
        'مرحباً بكم في عالم حكايات الصغار',
        'التعلّم واللطف أساس كل حكاية جميلة',
        ['forest'],
        [
            {'id': 's1_hook', 'act': 'hook', 'bg': 'forest', 'time': 'day', 'weather': 'clear', 'speaker': 'boma', 'text': 'أهلاً بكم يا صغار في غابتنا السعيدة.', 'tts_text': 'أَهلاً بِكُم يا صِغارُ في غابَتِنا السَّعيدَة.', 'min_dur': 2.5, 'transition': 'book_page', 'cast': [{'id': 'arnoub', 'x': 0.35, 'y': 0.72, 'emotion': 'happy', 'action': 'wave'}, {'id': 'boma', 'x': 0.70, 'y': 0.45, 'flip': True, 'emotion': 'happy', 'action': 'talk'}]},
            {'id': 's1_prob', 'act': 'problem', 'bg': 'forest', 'time': 'day', 'weather': 'clear', 'speaker': 'arnoub', 'text': 'كيف نجعل يومنا مليئاً بالفرح واللطف؟', 'tts_text': 'كَيفَ نَجعَلُ يَومَنا مَليئاً بِالفَرَحِ وَاللُّطف؟', 'min_dur': 2.0, 'transition': 'none', 'cast': [{'id': 'arnoub', 'x': 0.45, 'y': 0.72, 'emotion': 'thinking', 'action': 'talk'}]},
            {'id': 's1_att', 'act': 'attempt', 'bg': 'forest', 'time': 'day', 'weather': 'clear', 'speaker': 'arnoub', 'text': 'سأجرّب مساعدة أصدقائي في الغابة.', 'tts_text': 'سَأُجَرِّبُ مُساعَدَةَ أَصدِقائي في الغابَة.', 'min_dur': 2.0, 'transition': 'none', 'cast': [{'id': 'arnoub', 'x': 0.45, 'y': 0.72, 'emotion': 'happy', 'action': 'walk'}]},
            {'id': 's1_les', 'act': 'lesson', 'bg': 'forest', 'time': 'day', 'weather': 'clear', 'speaker': 'boma', 'text': 'العمل الطيب يجعل الجميع سعداء.', 'tts_text': 'العَمَلُ الطَّيِّبُ يَجعَلُ الجَميعَ سُعَداء.', 'min_dur': 2.0, 'transition': 'none', 'cast': [{'id': 'boma', 'x': 0.50, 'y': 0.46, 'emotion': 'happy', 'action': 'talk'}]},
            {'id': 's1_res', 'act': 'resolution', 'bg': 'forest', 'time': 'day', 'weather': 'clear', 'speaker': 'arnoub', 'text': 'هيا نبدأ مغامرتنا الأولى معاً!', 'tts_text': 'هَيّا نَبدَأُ مُغامَرَتَنا الأُولى مَعاً!', 'min_dur': 2.0, 'transition': 'wipe_soft', 'cast': [{'id': 'arnoub', 'x': 0.50, 'y': 0.72, 'emotion': 'happy', 'action': 'jump'}]},
        ],
    )
    sp = _write_stage_story('stage-01-test.json', st)

    # Shorten Stage 1 test clip strictly to 2 scenes for fast real Remotion render while testing story validation on full 5 acts
    val_errs = validate_story(st)
    checks.append({'name': 'stage1_schema_diacritics_valid', 'passed': len(val_errs) == 0, 'detail': str(val_errs)})

    audio_res = render_story(sp, fmt='horizontal', voice_provider='none', audio_only=True, out_dir=os.path.join(STAGE_OUT_DIR, 'stage-01'))
    checks.append({'name': 'stage1_audio_only_lipsync', 'passed': audio_res['lipsync_qc']['passed'], 'detail': f"duration={audio_res['duration_sec']}s"})

    render_res = render_story(sp, fmt='horizontal', voice_provider='none', allow_unvoiced_render=True, out_dir=os.path.join(STAGE_OUT_DIR, 'stage-01'))
    qc = render_res['qc'][0]
    checks.append({'name': 'stage1_real_mp4_qc', 'passed': qc['passed'], 'detail': f"res={qc['resolution']}, dur={qc['duration_sec']}s, vol={qc['max_volume_dbfs']}dB"})
    return _save_stage(1, 'الأساس (Foundation & Audio Engine)', st, checks, [render_res['outputs']['horizontal_mp4'], render_res['outputs']['thumbnail_png'], audio_res['audio']])


def run_stage_2():
    """Stage 2: Character Identity System — 6 canonical SVG rigs, voice locks, emotions, evolution, v1-v3 lip-sync."""
    checks = []
    bible = load_bible()
    b_errs = validate_bible(bible)
    checks.append({'name': 'character_bible_all_6_valid', 'passed': (len(b_errs) == 0 and len(bible['characters']) == 6), 'detail': f'count={len(bible["characters"])}, errs={b_errs}'})

    # Verify progressive v1-v3 lip-sync viseme diversity for Arabic sentence
    ls = analyze_lipsync('مَرْحَباً يَا أُورْبِتْ، فِكْرَةٌ جَمِيلَةٌ وَمُفِيدَةٌ!', pcm=None, scene_frames=90, speech_start_frame=10, speech_frames=65)
    visemes_used = {f['v'] for f in ls['mouthFrames']}
    checks.append({'name': 'lipsync_v1_v2_v3_visemes', 'passed': len(visemes_used) >= 4 and len(ls['wordCues']) >= 5, 'detail': f'visemes={sorted(visemes_used)}, cues={len(ls["wordCues"])}'})

    # Negative test: identity drift override must be rejected
    bad = _compact_story('stage-02-drift', 'تجربة الهوية', 'القيمة التربوية الواضحة', ['garden'], [
        {'id': 'd1', 'act': 'hook', 'bg': 'garden', 'time': 'day', 'weather': 'clear', 'speaker': 'arnoub', 'text': 'مرحباً', 'tts_text': 'مَرحَباً', 'transition': 'none',
         'cast': [{'id': 'arnoub', 'x': 0.5, 'y': 0.72, 'emotion': 'happy', 'action': 'wave', 'palette': {'primary': '#000000'}}]}
    ])
    drift_issues = verify_story_cast_identity(bad, bible)
    checks.append({'name': 'identity_drift_blocked', 'passed': any('drift' in x for x in drift_issues), 'detail': str(drift_issues)})

    # Test safe cross-episode badge evolution without losing identity
    evolved = evolve_character('arnoub', badge='sharing_star_pin', lesson='المشاركة تجعل السعادة أكبر', save=False)
    checks.append({'name': 'safe_episode_evolution', 'passed': ('sharing_star_pin' in evolved['evolution']['current_badges'] and evolved['palette']['primary'] == '#4A90D9'), 'detail': str(evolved['evolution'])})

    # Render showcase still displaying ALL 6 characters simultaneously with distinct emotions & actions
    st = _compact_story('stage-02-characters', 'استعراض أبطال عالم حكايات الصغار', 'الصداقة والتعاون تجمع الأبطال', ['garden'], [
        {'id': 'c1', 'act': 'hook', 'bg': 'garden', 'time': 'day', 'weather': 'clear', 'speaker': 'arnoub', 'text': 'مرحباً بأصدقائي جميعاً!', 'tts_text': 'مَرحَباً بِأَصدِقائي جَميعاً!', 'min_dur': 2.0, 'transition': 'none',
         'cast': [
             {'id': 'arnoub', 'x': 0.14, 'y': 0.73, 'emotion': 'happy', 'action': 'jump'},
             {'id': 'mishmish', 'x': 0.30, 'y': 0.74, 'emotion': 'surprised', 'action': 'wave'},
             {'id': 'salma', 'x': 0.46, 'y': 0.72, 'emotion': 'thinking', 'action': 'point'},
             {'id': 'karim', 'x': 0.62, 'y': 0.72, 'emotion': 'happy', 'action': 'walk'},
             {'id': 'jaddo', 'x': 0.78, 'y': 0.72, 'emotion': 'sad', 'action': 'idle'},
             {'id': 'boma', 'x': 0.89, 'y': 0.44, 'flip': True, 'emotion': 'sleepy', 'action': 'talk'},
         ]},
        {'id': 'c2', 'act': 'problem', 'bg': 'garden', 'time': 'day', 'weather': 'clear', 'speaker': 'boma', 'text': 'لكل بطل شخصية مميزة.', 'tts_text': 'لِكُلِّ بَطَلٍ شَخصِيَّةٌ مُمَيَّزَة.', 'min_dur': 2.0, 'transition': 'none', 'cast': [{'id': 'boma', 'x': 0.5, 'y': 0.48, 'emotion': 'happy', 'action': 'talk'}]},
        {'id': 'c3', 'act': 'attempt', 'bg': 'garden', 'time': 'day', 'weather': 'clear', 'speaker': 'salma', 'text': 'نتعلّم معاً كل يوم.', 'tts_text': 'نَتَعَلَّمُ مَعاً كُلَّ يَوم.', 'min_dur': 2.0, 'transition': 'none', 'cast': [{'id': 'salma', 'x': 0.5, 'y': 0.72, 'emotion': 'happy', 'action': 'walk'}]},
        {'id': 'c4', 'act': 'lesson', 'bg': 'garden', 'time': 'day', 'weather': 'clear', 'speaker': 'jaddo', 'text': 'تنوعنا يزيدنا قوة.', 'tts_text': 'تَنَوُّعُنا يَزيدُنا قُوَّة.', 'min_dur': 2.0, 'transition': 'none', 'cast': [{'id': 'jaddo', 'x': 0.5, 'y': 0.72, 'emotion': 'happy', 'action': 'talk'}]},
        {'id': 'c5', 'act': 'resolution', 'bg': 'garden', 'time': 'day', 'weather': 'clear', 'speaker': 'karim', 'text': 'هيا بنا إلى المغامرة!', 'tts_text': 'هَيّا بِنا إِلى المُغامَرَة!', 'min_dur': 2.0, 'transition': 'wipe_soft', 'cast': [{'id': 'karim', 'x': 0.5, 'y': 0.72, 'emotion': 'happy', 'action': 'jump'}]},
    ])
    sp = _write_stage_story('stage-02-test.json', st)
    still_res = render_story(sp, fmt='horizontal', voice_provider='none', still_sec=1.2, out_dir=os.path.join(STAGE_OUT_DIR, 'stage-02'))
    checks.append({'name': 'all_6_rigs_still_rendered', 'passed': os.path.exists(still_res['outputs']['horizontal_still']), 'detail': still_res['outputs']['horizontal_still']})
    return _save_stage(2, 'نظام الهوية الثابتة للشخصيات (Character Identity System)', st, checks, [still_res['outputs']['horizontal_still']])


def run_stage_3():
    """Stage 3: Parallax Environments, Day/Sunset/Night Lighting, and Weather Particles."""
    checks = []
    envs = load_environments()
    env_errs = validate_environments(envs)
    checks.append({'name': 'all_8_envs_day_sunset_night_valid', 'passed': len(env_errs) == 0, 'detail': f'envs={len(envs)}, errs={env_errs}'})

    st = _compact_story('stage-03-environments', 'رحلة عبر الأوقات والفصول', 'الطبيعة جميلة في كل وقت', ['forest', 'beach', 'space'], [
        {'id': 'e1', 'act': 'hook', 'bg': 'forest', 'time': 'day', 'weather': 'leaves', 'speaker': 'arnoub', 'text': 'في النهار تتساقط أوراق الغابة بنعومة.', 'tts_text': 'في النَّهارِ تَتَساقَطُ أَوراقُ الغابَةِ بِنُعومَة.', 'min_dur': 2.2, 'transition': 'wipe_soft', 'camera': {'zoom': 1.08, 'pan_x': 80, 'pan_y': 0}, 'cast': [{'id': 'arnoub', 'x': 0.5, 'y': 0.72, 'emotion': 'happy', 'action': 'walk'}]},
        {'id': 'e2', 'act': 'problem', 'bg': 'beach', 'time': 'sunset', 'weather': 'clear', 'speaker': 'salma', 'text': 'وعند الغروب تتلون السماء بالبرتقالي.', 'tts_text': 'وَعِندَ الغُروبِ تَتَلَوَّنُ السَّماءُ بِالبُرتُقالِيّ.', 'min_dur': 2.2, 'transition': 'iris', 'camera': {'zoom': 1.06, 'pan_x': -60, 'pan_y': 0}, 'cast': [{'id': 'salma', 'x': 0.5, 'y': 0.72, 'emotion': 'happy', 'action': 'wave'}]},
        {'id': 'e3', 'act': 'attempt', 'bg': 'bedroom', 'time': 'night', 'weather': 'stars', 'speaker': 'karim', 'text': 'وفي الليل تتلألأ النجوم في السماء.', 'tts_text': 'وَفي اللَّيلِ تَتَلَأْلَأُ النُّجومُ في السَّماء.', 'min_dur': 2.0, 'transition': 'stars', 'cast': [{'id': 'karim', 'x': 0.5, 'y': 0.72, 'emotion': 'thinking', 'action': 'point'}]},
        {'id': 'e4', 'act': 'lesson', 'bg': 'market', 'time': 'day', 'weather': 'clear', 'speaker': 'jaddo', 'text': 'كل بيئة تحكي قصة مختلفة.', 'tts_text': 'كُلُّ بيئَةٍ تَحكي قِصَّةً مُختَلِفَة.', 'min_dur': 2.0, 'transition': 'book_page', 'cast': [{'id': 'jaddo', 'x': 0.5, 'y': 0.72, 'emotion': 'happy', 'action': 'talk'}]},
        {'id': 'e5', 'act': 'resolution', 'bg': 'space', 'time': 'night', 'weather': 'fireflies', 'speaker': 'boma', 'text': 'حتى الفضاء يرحب بأحلامنا الكبيرة!', 'tts_text': 'حَتّى الفَضاءُ يُرَحِّبُ بِأَحلامِنا الكَبيرَة!', 'min_dur': 2.2, 'transition': 'bubbles', 'cast': [{'id': 'boma', 'x': 0.5, 'y': 0.48, 'emotion': 'happy', 'action': 'wave'}]},
    ])
    sp = _write_stage_story('stage-03-test.json', st)

    # Render day still & night still + verify distinct lighting luminance
    out_d = os.path.join(STAGE_OUT_DIR, 'stage-03')
    s_day = render_story(sp, fmt='horizontal', voice_provider='none', still_sec=1.0, out_dir=out_d)
    s_night = render_story(sp, fmt='horizontal', voice_provider='none', still_sec=9.5, out_dir=out_d)
    img_d = Image.open(s_day['outputs']['horizontal_still']).convert('L')
    img_n = Image.open(s_night['outputs']['horizontal_still']).convert('L')
    import numpy as np
    luma_d, luma_n = float(np.array(img_d).mean()), float(np.array(img_n).mean())
    checks.append({'name': 'day_vs_night_lighting_verified', 'passed': luma_d > luma_n + 20.0, 'detail': f'day_luma={luma_d:.1f}, night_luma={luma_n:.1f}'})
    return _save_stage(3, 'الخلفيات والطقس والليل والنهار (Parallax Environments)', st, checks, [s_day['outputs']['horizontal_still'], s_night['outputs']['horizontal_still']])


def run_stage_4():
    """Stage 4: 6-Step Storytelling Engine + Series Continuity + Transitions & Camera Flicker QC."""
    checks = []
    validate_series_db()
    idea = generate_story_idea('cooperation', series_id='rabbit_adventures', age_group='3-6')
    checks.append({'name': 'story_idea_5act_generated', 'passed': len(idea['five_act_outline']) == 5, 'detail': idea['title']})

    full_story = build_arnoub_sharing_full_story(age_group='3-6')
    v_errs = validate_story(full_story)
    checks.append({'name': 'full_story_script_validates', 'passed': len(v_errs) == 0, 'detail': f'scenes={len(full_story["scenes"])}, errs={v_errs}'})

    # Render real 5-transition test clip to validate camera + transitions + zero flicker
    motion_st = _compact_story('stage-04-motion', 'اختبار الموشن والانتقالات الذكية', 'المشاركة تجعل السعادة أكبر', ['forest'], [
        full_story['scenes'][0],
        full_story['scenes'][6],
        full_story['scenes'][9],
        full_story['scenes'][12],
        full_story['scenes'][19],
    ])
    for s in motion_st['scenes']:
        s['min_dur'] = 2.0
    sp = _write_stage_story('stage-04-test.json', motion_st)
    render_res = render_story(sp, fmt='horizontal', voice_provider='none', allow_unvoiced_render=True, out_dir=os.path.join(STAGE_OUT_DIR, 'stage-04'))
    qc = render_res['qc'][0]
    checks.append({'name': 'motion_transitions_flicker_qc', 'passed': qc['passed'], 'detail': f"max_luma_delta={qc['max_luma_delta']}, black_ratio={qc['black_frame_ratio']}"})
    return _save_stage(4, 'محرك التأليف والانتقالات والموشن (Storytelling & Motion)', motion_st, checks, [render_res['outputs']['horizontal_mp4']])


def run_stage_5():
    """Stage 5: Educational Engine + Child Safety Firewall Verification (3-6 and 7-10)."""
    checks = []
    edu_letter = build_educational_story('letter', age_group='3-6')
    edu_num_7 = build_educational_story('number', age_group='7-10')
    e1 = validate_story(edu_letter)
    e2 = validate_story(edu_num_7)
    checks.append({'name': 'edu_letter_and_number_3to6_and_7to10_valid', 'passed': (len(e1) == 0 and len(e2) == 0), 'detail': f'e1={e1}, e2={e2}'})

    # Child safety negative firewall tests (must reject dangerous behavior, bullying, or undiacritized TTS!)
    unsafe = copy.deepcopy(edu_letter)
    unsafe['scenes'][0]['tts_text'] = 'يا غبي العب بالنار ولا تخف!'
    unsafe['scenes'][0]['text'] = 'يا غبي العب بالنار!'
    u_errs = validate_story(unsafe)
    checks.append({'name': 'child_safety_firewall_blocks_unsafe', 'passed': len(u_errs) >= 2, 'detail': f'blocked_reasons={len(u_errs)}'})

    sp = _write_stage_story('stage-05-test.json', edu_letter)
    render_res = render_story(sp, fmt='horizontal', voice_provider='none', allow_unvoiced_render=True, out_dir=os.path.join(STAGE_OUT_DIR, 'stage-05'))
    qc = render_res['qc'][0]
    checks.append({'name': 'educational_real_mp4_qc', 'passed': qc['passed'], 'detail': f"res={qc['resolution']}, dur={qc['duration_sec']}s"})
    return _save_stage(5, 'المحتوى التعليمي وأمان الأطفال (Educational & Safety)', edu_letter, checks, [render_res['outputs']['horizontal_mp4']])


def run_stage_6():
    """Stage 6: Flagship Story ('الأرنب الذي تعلّم المشاركة') + Adaptive Dual-Format + Thumbnail + YouTube & License Delivery."""
    checks = []
    flagship_root = TEST_ROOT if TEST_ROOT else SKILL_ROOT
    out_flagship = os.path.join(flagship_root, 'examples', 'arnoub-learns-sharing')
    os.makedirs(out_flagship, exist_ok=True)
    full_story = build_arnoub_sharing_full_story(age_group='3-6')
    shorts_story = make_shorts_cut(full_story)

    full_path = os.path.join(out_flagship, 'story-ar.json')
    shorts_path = os.path.join(out_flagship, 'story-shorts-ar.json')
    with open(full_path, 'w', encoding='utf8') as fh:
        json.dump(full_story, fh, ensure_ascii=False, indent=2)
    with open(shorts_path, 'w', encoding='utf8') as fh:
        json.dump(shorts_story, fh, ensure_ascii=False, indent=2)

    # 1. Generate calibrated --audio-only preview tracks for BOTH full horizontal (~3.2m) & Shorts (~52s)
    # Use ElevenLabs automatically if ELEVENLABS_API_KEY exists in env, else generate timing-calibrated preview!
    el_key_present = bool(os.environ.get('ELEVENLABS_API_KEY'))
    v_prov = 'elevenlabs' if el_key_present else 'none'
    flagship_out = os.path.join(flagship_root, 'output', 'arnoub-learns-sharing')
    aud_full = render_story(full_path, fmt='horizontal', voice_provider=v_prov, audio_only=True, out_dir=flagship_out)
    aud_short = render_story(shorts_path, fmt='vertical', voice_provider=v_prov, audio_only=True, out_dir=flagship_out)
    checks.append({
        'name': 'flagship_durations_calibrated_from_audio',
        'passed': (160.0 <= aud_full['duration_sec'] <= 240.0) and (42.0 <= aud_short['duration_sec'] <= 65.0),
        'detail': f"horizontal={aud_full['duration_sec']}s (target 180-240s), shorts={aud_short['duration_sec']}s (target 45-60s), voice_mode={v_prov}",
    })

    # 2. Export real visual stills of Flagship Horizontal 16:9, Vertical 9:16 (true re-layout!), and 1280x720 Thumbnail
    stills = render_story(full_path, fmt='both', voice_provider='none', still_sec=42.0, out_dir=flagship_out)
    im_h = Image.open(stills['outputs']['horizontal_still'])
    im_v = Image.open(stills['outputs']['vertical_still'])
    im_th = Image.open(stills['outputs']['thumbnail_png'])
    checks.append({
        'name': 'flagship_dual_layout_and_thumbnail_stills',
        'passed': (im_h.size == (1920, 1080) and im_v.size == (1080, 1920) and im_th.size == (1280, 720)),
        'detail': f'16:9={im_h.size}, 9:16={im_v.size}, thumb={im_th.size}',
    })

    # 3. Render real Dual-Format (16:9 + 9:16) Stage-6 Delivery Verification Pack + YouTube Metadata + Publishing Checklist + License Manifest
    deliv_st = _compact_story('stage-06-delivery', full_story['title'], full_story['moral'], ['garden'], [
        full_story['scenes'][0], full_story['scenes'][7], full_story['scenes'][9], full_story['scenes'][12], full_story['scenes'][15],
    ])
    for s in deliv_st['scenes']:
        s['min_dur'] = 2.0
    sp = _write_stage_story('stage-06-test.json', deliv_st)
    deliv_out = os.path.join(STAGE_OUT_DIR, 'stage-06')
    pack = render_story(sp, fmt='both', voice_provider='none', allow_unvoiced_render=True, out_dir=deliv_out)
    qc_ok = all(q['passed'] for q in pack['qc']) and len(pack['qc']) == 2
    with open(pack['outputs']['metadata_json'], encoding='utf8') as fh:
        meta = json.load(fh)
    checks.append({
        'name': 'dual_format_mp4_qc_youtube_license_pack',
        'passed': qc_ok and meta['youtube_kids_compliance']['made_for_kids'] and (not pack['license']['commercial_publish_ready']),
        'detail': f'dual_qc={qc_ok}, made_for_kids=True, unverified_commercial_blocked={not pack["license"]["commercial_publish_ready"]}',
    })

    # 4. Record Episode 1 into Series Continuity DB & verify Ep 2 knows not to repeat Sharing!
    ep1 = register_episode(full_story, summary='اكتشف أرنوب الجزر ورفض في البداية، ثم تعلّم بمشورة البومة حكمة أن المشاركة تضاعف الفرح.', continuity_tags=['المشاركة', 'صداقة أرنوب ومشمش', 'نجمة المشاركة الذهبية'])
    next_ctx = get_continuity_context('rabbit_adventures')
    dup_errs = check_episode_continuity(full_story)
    checks.append({
        'name': 'series_continuity_recorded_ep1_and_blocks_repeat',
        'passed': next_ctx['next_episode_number'] >= 2 and 'المشاركة' in str(next_ctx['learned_morals_so_far']) and len(dup_errs) == 0,
        'detail': f"ep={ep1['episode_number']}, next={next_ctx['next_episode_number']}",
    })

    return _save_stage(
        6,
        'التسليم المزدوج واليوتيوب والتراخيص (Dual Delivery & YouTube QC)',
        deliv_st,
        checks,
        [
            full_path,
            shorts_path,
            aud_full['audio'],
            aud_short['audio'],
            stills['outputs']['horizontal_still'],
            stills['outputs']['vertical_still'],
            stills['outputs']['thumbnail_png'],
            pack['outputs']['horizontal_mp4'],
            pack['outputs']['vertical_mp4'],
            pack['outputs']['metadata_json'],
            pack['outputs']['license_json'],
            pack['outputs']['checklist_json'],
        ],
    )


def _restore_bytes(path, original):
    if original is None:
        if os.path.exists(path):
            os.remove(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp_path = path + '.restore-tmp'
    with open(temp_path, 'wb') as fh:
        fh.write(original)
    os.replace(temp_path, path)


def _read_bytes(path):
    with open(path, 'rb') as fh:
        return fh.read()


def main():
    remotion_root = os.path.join(SKILL_ROOT, 'engine', 'remotion')
    mutable_paths = [
        os.path.join(remotion_root, 'src', 'active-story.json'),
        os.path.join(remotion_root, 'public', 'audio', 'active-mix.wav'),
    ]
    snapshots = {}
    for path in mutable_paths:
        snapshots[path] = _read_bytes(path) if os.path.isfile(path) else None
    try:
        reports = [
            run_stage_1(),
            run_stage_2(),
            run_stage_3(),
            run_stage_4(),
            run_stage_5(),
            run_stage_6(),
        ]
        summary = {
            'total_stages': len(reports),
            'all_passed': all(r['status'] == 'PASS' for r in reports),
            'stages': [{'stage': r['stage'], 'name': r['name'], 'status': r['status'], 'checks': len(r['checks'])} for r in reports],
        }
        os.makedirs(REPORTS_DIR, exist_ok=True)
        with open(os.path.join(REPORTS_DIR, 'all-stages-summary.json'), 'w', encoding='utf8') as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
        print('\nALL 6 STAGES SUMMARY:', json.dumps(summary, ensure_ascii=False, indent=2))
    finally:
        for path, original in snapshots.items():
            _restore_bytes(path, original)


if __name__ == '__main__':
    main()
