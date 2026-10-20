"""Host preflight: resolve authorized bundle and matching saved photo artifacts."""
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REQUIRED_MODEL=('metrics.json','encoder.pt','head.npz','features.npz','validation_predictions.csv')


def main():
    default=ROOT/'artifacts/pawpularity/FurCast_Pawpularity_Processed_v1'
    data_latest=ROOT/'artifacts/pawpularity-data-latest.json'
    if data_latest.is_file(): default=Path(json.loads(data_latest.read_text())['bundle'])
    bundle=Path(os.environ.get('PAWPULARITY_BUNDLE',default)).resolve()
    needed=[bundle/'Pawpularity_Photos_300.zip']+[bundle/'processed'/name for name in
        ('image_inputs.csv','prepared_image_manifest.csv','labels_train.csv','labels_validation.csv')]
    missing=[str(p) for p in needed if not p.is_file()]
    if missing:
        raise FileNotFoundError('Pawpularity requires the real processed bundle. Set PAWPULARITY_BUNDLE. Missing:\n'+'\n'.join(missing))
    source=os.environ.get('PAWPULARITY_MODEL_DIR')
    latest=ROOT/'artifacts/pawpularity-latest.json'
    if not source and latest.is_file(): source=json.loads(latest.read_text())['model_dir']
    requested=os.environ.get('PAWPULARITY_MODE','auto')
    if requested not in ('auto','train','reuse'): raise ValueError('PAWPULARITY_MODE must be auto, train or reuse')
    available=source and all((Path(source)/name).is_file() for name in REQUIRED_MODEL)
    mode=('reuse' if available else 'train') if requested=='auto' else requested
    if mode=='reuse' and not available:
        raise FileNotFoundError('Reuse requires PAWPULARITY_MODEL_DIR with '+', '.join(REQUIRED_MODEL))
    saved=Path(source).resolve() if mode=='reuse' else Path(os.environ['TEAM_OUTPUT_ROOT']).resolve()
    print(json.dumps({'bundle':str(bundle),'mode':mode,'model_dir':str(saved)}))

if __name__=='__main__': main()
