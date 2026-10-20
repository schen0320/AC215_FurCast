"""Thin container adapters; learning code and defaults remain on team branches."""
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys


def run(*args):
    subprocess.run([sys.executable,*map(str,args)],check=True)


def main():
    stage=sys.argv[1]
    if stage=='adoption':
        data_dir=os.environ.get('ADOPTION_DATA_DIR','/data/prepared/petfinder_adoption')
        output=Path('/outputs/adoption')
        if os.environ.get('TEAM_MODE')=='reuse':
            old=list(Path('/models/adoption').glob('petfinder_*')) or [Path('/models/adoption/reused')]
            if len(old)!=1: raise RuntimeError('Expected one saved adoption run')
            dest=output/'reused'; dest.mkdir(parents=True)
            for name in ('baseline_model.joblib','run_manifest.json','validation_selected.json','feature_names.json'):
                shutil.copy2(old[0]/name,dest/name)
        else:
            run('-m','adoption_training','--data-dir',data_dir,'--output-dir',output)
        runs=list(output.glob('petfinder_*')) or [output/'reused']
        if len(runs)!=1: raise RuntimeError('Expected one adoption run')
        run('-m','adoption_training.evaluate_test','--data-dir',data_dir,'--run-dir',runs[0])
        (output/'selected_run.json').write_text(json.dumps({'run_dir':str(runs[0])},indent=2))
    elif stage=='austin-train':
        if os.environ.get('TEAM_MODE')=='reuse':
            shutil.copytree('/models/austin/product_v1','/workspace/results/product_v1',dirs_exist_ok=True)
            # Preserve the original fitted models; the evaluation stage never fits.
        else:
            run('scripts/train_baselines.py')
    elif stage=='austin-preprocessing':
        if os.environ.get('TEAM_MODE')=='reuse':
            shutil.copytree('/models/austin/austin_current_competing','/workspace/results/austin_current_competing')
            return
        run('furcast_data.py','austin','--era','current','--intakes','/source/raw/pyqf-r2dc.json',
            '--outcomes','/source/raw/gsvs-ypi7.json','--cutoff','2026-10-11T19:00:00-05:00',
            '--out','/workspace/results/austin_current')
        run('export_competing_arrays.py','--input','/workspace/results/austin_current',
            '--out','/workspace/results/austin_current_competing')
    else: raise ValueError(stage)

if __name__=='__main__': main()
