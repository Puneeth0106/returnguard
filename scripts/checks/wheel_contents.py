"""Compare both wheel payloads with tracked package source and prompt files."""
import sys
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[2]
for project, package in [('backend', 'app'), ('worker', 'pipeline')]:
    wheels = list(Path(sys.argv[1]).glob(f'returnguard_{project}-*.whl'))
    assert len(wheels) == 1, wheels
    expected = {str(p.relative_to(root / project))
                for p in (root / project / package).rglob('*')
                if p.is_file() and p.suffix in {'.py', '.md'}}
    with ZipFile(wheels[0]) as wheel:
        payload = {n for n in wheel.namelist() if n.startswith(package + '/')}
        assert payload == expected, {'missing': expected - payload, 'unexpected': payload - expected}
        assert not any(Path(n).name.startswith('.env') or '__pycache__' in n
                       for n in wheel.namelist())
    print(f'{project}: {len(expected)} source/prompt files match installed wheel payload')
