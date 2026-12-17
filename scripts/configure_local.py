"""Generate machine-specific configuration without overwriting local edits."""
from pathlib import Path
root = Path(__file__).resolve().parents[1] / 'DaceDSX-main'
for component in ['SimService', 'pandapowerWrapper']:
    target = root / component / 'config.properties'
    content = target.with_suffix('.properties.in').read_text(encoding='utf-8').replace('@DACE_ROOT@', root.as_posix())
    if target.exists() and target.read_text(encoding='utf-8') != content:
        raise SystemExit(f'Existing local settings differ. Back up or move {target} first.')
    target.write_text(content, encoding='utf-8')
    print(target)
