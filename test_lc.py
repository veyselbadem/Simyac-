import sys
sys.path.insert(0, 'c:\\Simyaci')

from simyaci.config.simyaci import load_config
import json

config = load_config('simyaci/config/simyaci.toml')
print('Config loaded')
print('Models:', json.dumps(config.get('models', {}), indent=2, ensure_ascii=False))

profiles = config.get('models', {})
print('\nProfile types:')
for key, val in profiles.items():
    type_val = val.get('type', '')
    starts_live = type_val.startswith('live')
    print(f'  {key}: type={type_val}, starts_with_live={starts_live}')
    
any_live = any(p.get('type', '').startswith('live') for p in profiles.values())
print(f'\nAny live profile: {any_live}')