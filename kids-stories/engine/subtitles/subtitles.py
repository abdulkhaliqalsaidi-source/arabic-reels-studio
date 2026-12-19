"""Arabic Child-Friendly Subtitle Line Wrapper & Safe-Zone Boundary Checker."""
import re


def wrap_arabic_subtitles(text, max_chars_per_line=36, max_lines=2):
    """Wrap clean undiacritized Arabic text into balanced lines fitting safe boxes."""
    words = [w for w in re.sub(r'\s+', ' ', (text or '')).strip().split(' ') if w]
    if not words:
        return []
    lines = []
    cur = ''
    for w in words:
        cand = f'{cur} {w}'.strip() if cur else w
        if len(cand) <= max_chars_per_line:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    elif cur and lines:
        # Append trailing short words if space allows without breaking safe width hard limit
        last = f'{lines[-1]} {cur}'.strip()
        if len(last) <= int(max_chars_per_line * 1.25):
            lines[-1] = last
    return lines


def check_subtitle_safety(story, age_profile):
    """Verify every scene keeps clean on-screen `text` separate from diacritized `tts_text` and fits safe limits."""
    max_words = int(age_profile.get('max_words_per_scene', 25))
    max_chars = int(age_profile.get('max_chars_per_caption_line', 38))
    issues = []
    for sc in story.get('scenes', []):
        txt = sc.get('text', '')
        tts = sc.get('tts_text', '')
        diac_n = len(re.findall(r'[\u064B-\u0652]', txt))
        let_n = max(1, len(re.findall(r'[\u0621-\u064A]', txt)))
        if (diac_n / float(let_n)) > 0.18:
            issues.append(f"{sc['id']}: on-screen 'text' has heavy diacritics ({diac_n}/{let_n}); keep it clean for crisp kids reading.")
        wc = len(txt.split())
        if wc > max_words:
            issues.append(f"{sc['id']}: text word count {wc} exceeds age profile limit {max_words}.")
        lines = wrap_arabic_subtitles(txt, max_chars_per_line=max_chars, max_lines=3)
        if len(lines) > 2:
            issues.append(f"{sc['id']}: wraps to {len(lines)} lines (> 2), risking subtitle overflow.")
        if not tts.strip():
            issues.append(f"{sc['id']}: missing 'tts_text'.")
    return issues
