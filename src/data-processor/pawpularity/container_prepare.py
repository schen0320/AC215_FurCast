"""Rebuild the frozen photo bundle from the authenticated raw archive."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from pawpularity_inputs import CONTRACT, extract, check_raw, check_reference

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive', type=Path, required=True)
    p.add_argument('--reference', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a=p.parse_args()
    if a.output.exists():
        raise FileExistsError('Choose a fresh run directory; existing outputs are preserved.')
    contract=json.loads(CONTRACT.read_text())
    check_reference(a.reference, contract)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        raw=Path(tmp)/'raw'
        extract(a.archive,raw,contract)
        check_raw(raw,contract)
        a.output.mkdir()
        source=Path(__file__).parent
        subprocess.run([sys.executable,str(source/'prepare_pawpularity.py'),
            '--raw',str(raw),'--external-manifest',str(a.reference/'breed_fingerprints.csv'),
            '--external-manifest',str(a.reference/'petfinder_fingerprints.csv'),
            '--out',str(a.output/'processed'),'--export-images',str(a.output/'Pawpularity_Photos_300.zip'),
            '--size','300','--workers','4'],check=True)
        subprocess.run([sys.executable,str(source/'validate_pawpularity_outputs.py'),
            '--out',str(a.output/'processed'),'--photos',str(a.output/'Pawpularity_Photos_300.zip'),
            '--report',str(a.output/'validation.json')],check=True)

if __name__=='__main__':
    main()
