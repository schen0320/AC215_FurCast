"""Materialize pinned team branch snapshots without switching or merging branches."""
import io
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]

def main():
    sources = json.loads((ROOT/'team_sources.json').read_text())
    for name, entry in sources.items():
        target = ROOT/'team_components'/name
        marker = target/'snapshot_source.json'
        if marker.exists():
            if json.loads(marker.read_text()) != entry:
                raise RuntimeError(f'{target} has another snapshot; preserve it and choose a new directory')
            print(name, entry['commit'], '(already materialized)')
            continue
        if target.exists():
            raise FileExistsError(f'Incomplete snapshot: {target}')
        raw = subprocess.check_output(['git','-C',str(ROOT),'archive',entry['commit'],*entry['paths']])
        target.mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            for member in archive:
                dest=(target/member.name).resolve()
                if not dest.is_relative_to(target.resolve()) or not (member.isdir() or member.isfile()):
                    raise ValueError('Unsafe source archive member')
                if member.isdir(): dest.mkdir(parents=True,exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with archive.extractfile(member) as source, dest.open('wb') as output:
                        output.write(source.read())
        marker.write_text(json.dumps(entry,indent=2)+'\n')
        print(name, entry['commit'])

if __name__ == '__main__': main()
