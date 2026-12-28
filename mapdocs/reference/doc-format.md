# Map Documentary JSON Format

```json
{
  "lang": "ar | en",
  "theme": "dark_geo | vox | vintage | satellite",
  "music": "documentary | tension | epic | none | path/to/track.mp3",
  "voice": "elevenlabs | free | openrouter | files | none",
  "captions": true,
  "beats": [
    {
      "dur": 4.0,
      "tag": "وثائقي جغرافي",
      "title": ["لماذا ^باب المندب^", "أخطر ممر في *العالم*؟"],
      "label": "البحر الأحمر",
      "cam": {"lon": 43.3, "lat": 12.6, "zoom": 22, "drift": 0.08},
      "highlight": {"YEM": "gold", "DJI": "cyan"},
      "routes": [
        {"points": [[54.0, 12.0], [45.0, 12.2], [43.35, 12.62], [38.5, 20.0], [32.5, 29.9]], "color": "gold", "dashed": true}
      ],
      "pins": [
        {"lon": 43.35, "lat": 12.62, "label": "مضيق باب المندب", "color": "red", "pulse": true}
      ],
      "measure": {"from": [43.45, 12.68], "to": [43.25, 12.48], "label": "29 كم فقط", "color": "red"},
      "stat": {"value": 12, "suffix": "%", "label": "من تجارة العالم", "sub": "تعبر هذا الممر سنوياً", "color": "gold"},
      "sfx": ["boom", "radar"],
      "say": "نص العرض النظيف بدون تشكيل.",
      "tts": "نَصُّ النُّطْقِ المَضْبُوطِ بِوَقْفٍ طَبِيعِيٍّ."
    }
  ]
}
```

For Arabic narration, write the complete spoken line in `tts` with full diacritics, including names and numbers, so the voice pronounces it correctly. Keep `say` without diacritics because it supplies the on-screen captions. Keep other on-screen fields such as `tag`, `title`, `label`, `pins[].label`, `quote`, `end_tag`, and `end_text` without diacritics as well. Provide `tts` whenever the spoken Arabic needs diacritics while its on-screen caption should stay unvocalized.

## Common ISO-A3 Country Codes (`highlight`)
- Yemen: `YEM`, Djibouti: `DJI`, Eritrea: `ERI`, Egypt: `EGY`, Saudi Arabia: `SAU`, Oman: `OMN`, Somalia: `SOM`, Sudan: `SDN`, UAE: `ARE`, Iran: `IRN`, Turkey: `TUR`, China: `CHN`, India: `IND`, Italy: `ITA`, Spain: `ESP`, United Kingdom: `GBR`.
