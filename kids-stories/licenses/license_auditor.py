"""Asset License Auditor & Commercial Eligibility Gate for kids-stories."""
import json
import os
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SKILL_ROOT)
from schemas.validator import validate_file  # noqa: E402

MANIFEST_PATH = os.path.join(SKILL_ROOT, 'licenses', 'manifest.json')
MANIFEST_SCHEMA = os.path.join(SKILL_ROOT, 'schemas', 'license-manifest.schema.json')


def load_manifest():
    with open(MANIFEST_PATH, encoding='utf8') as fh:
        return json.load(fh)


def audit_release_licenses(voice_provider, elevenlabs_tier_info=None, team_size_le_3=True, remotion_paid_license=False, external_assets=None):
    """Build per-video license report & block commercial release if unverified/non-commercial."""
    manifest = load_manifest()
    schema_errs = validate_file(manifest, MANIFEST_SCHEMA)
    blockers = []
    warnings = []

    if schema_errs:
        blockers.append(f'License manifest schema errors: {schema_errs}')

    if not team_size_le_3 and not remotion_paid_license:
        blockers.append('Remotion commercial automation for >3-person company requires a paid Remotion Company/Cloud license ($0.01/render, min $100/mo).')

    el_status = 'not_used'
    if voice_provider == 'elevenlabs':
        tier = (elevenlabs_tier_info or {}).get('tier', 'unverified').lower()
        status = (elevenlabs_tier_info or {}).get('status', 'unknown')
        el_status = f'{tier} ({status})'
        paid_tiers = {'starter', 'creator', 'pro', 'independent_publisher', 'growing_business', 'scale', 'business', 'enterprise'}
        if tier == 'free':
            blockers.append('ElevenLabs subscription tier is FREE: outputs are non-commercial only per ElevenLabs Terms. Commercial release blocked.')
        elif tier not in paid_tiers:
            blockers.append(f'ElevenLabs subscription could not be verified as a paid commercial tier (detected: {el_status}). Commercial release blocked until verified.')
    elif voice_provider == 'free':
        blockers.append('Free Edge TTS is disabled by channel quality rules & non-commercial policy.')
    elif voice_provider == 'none':
        warnings.append('Render running with silent/music-only track (--voice none) — preview/test mode.')

    for ext in (external_assets or []):
        if ext.get('license', '').lower() in ('', 'unknown', 'unverified'):
            blockers.append(f'External asset {ext.get("name", "?")} lacks verified license.')

    commercial_eligible = len(blockers) == 0 and voice_provider in ('elevenlabs', 'files')
    return {
        'manifest_version': manifest['manifest_version'],
        'schema_valid': len(schema_errs) == 0,
        'voice_provider': voice_provider,
        'elevenlabs_subscription': elevenlabs_tier_info or {'tier': el_status},
        'remotion_eligibility': 'free_tier_team_le_3' if team_size_le_3 else ('paid_license' if remotion_paid_license else 'unlicensed'),
        'music_provenance': 'original_code_synthesis_zero_third_party_samples',
        'commercial_publish_ready': commercial_eligible,
        'blockers': blockers,
        'warnings': warnings,
        'assets': manifest['assets'],
    }
