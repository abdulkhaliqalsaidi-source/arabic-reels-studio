"""Environment validator & stage-manifest registry for all 8 parallax worlds."""
import json
import os

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_SPEC_PATH = os.path.join(SKILL_ROOT, 'environments', 'environments_spec.json')
REQUIRED_ENVS = ('forest', 'house', 'bedroom', 'school', 'garden', 'beach', 'space', 'market')
REQUIRED_TIMES = ('day', 'sunset', 'night')


def load_environments():
    with open(ENV_SPEC_PATH, encoding='utf8') as fh:
        data = json.load(fh)
    # Create structured per-environment spec files inside each subfolder
    for env_id, spec in data.items():
        d = os.path.join(SKILL_ROOT, 'environments', env_id)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f'{env_id}.env.json'), 'w', encoding='utf8') as efh:
            json.dump(spec, efh, ensure_ascii=False, indent=2)
    return data


def validate_environments(data=None):
    data = data or load_environments()
    errors = []
    for eid in REQUIRED_ENVS:
        if eid not in data:
            errors.append(f'Missing required environment: {eid}')
            continue
        pals = data[eid].get('palettes', {})
        for tm in REQUIRED_TIMES:
            if tm not in pals:
                errors.append(f'{eid}: missing time-of-day palette {tm!r}')
    return errors
