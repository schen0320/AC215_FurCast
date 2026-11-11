"""Independent controller: package training source or submit a Vertex job."""
import argparse
import os
from pathlib import Path
from package import build_package, publish_package
from submit import submit_training


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument('--package', action='store_true', help='Build and upload source tar.gz')
    action.add_argument('--train', action='store_true', help='Upload current source, then train on Vertex')
    p.add_argument('--local-only', action='store_true', help='With --package, build without uploading')
    p.add_argument('--project', default=os.getenv('PROJECT_ID', 'ac215-508611'))
    p.add_argument('--region', default=os.getenv('REGION', 'us-central1'))
    root = os.getenv('DATA_BUCKET', 'gs://ac215-furcast').rstrip('/') + '/austin/v2'
    p.add_argument('--package-uri', default=root+'/code/austin-los-trainer.tar.gz')
    p.add_argument('--data-uri', help='Explicit dataset override; default selects current for Cox/KM, combined for LGBM')
    p.add_argument('--model-uri', help='Default: v2/model/<model>')
    p.add_argument('--image', default=os.getenv('AR_REPO', 'us-central1-docker.pkg.dev/ac215-508611/furcast215')+'/austin-trainer-runtime:v2')
    p.add_argument('--model', choices=['km_baseline', 'cox_cs', 'lgbm'], default='cox_cs')
    p.add_argument('--legacy-min-year', default='')
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--config', default='')
    p.add_argument('--machine-type', default='n1-standard-4')
    p.add_argument('--output', default='/workspace/austin-los-trainer.tar.gz')
    a = p.parse_args(argv)
    kind = 'combined' if a.model == 'lgbm' else 'current'
    a.data_uri = a.data_uri or os.getenv('AUSTIN_'+kind.upper()+'_DATA_URI', root+'/'+kind+'/clean.zip')
    a.model_uri = a.model_uri or root+'/model/'+a.model
    if a.local_only and not a.package:
        p.error('--local-only requires --package')
    if a.local_only:
        print(build_package(a.output))
        return
    for uri in (a.package_uri, a.data_uri, a.model_uri):
        if not uri.startswith('gs://'):
            p.error('Cloud inputs/outputs must use gs:// URIs')
    publish_package(a.project, a.package_uri, a.output)
    if a.train:
        submit_training(a.project, a.region, os.environ['SERVICE_ACCOUNT'],
                        a.image, a.package_uri, a.data_uri, a.model_uri, a.model, a.seed,
                        a.machine_type, a.config, os.getenv('WANDB_ENTITY', 'furcast215'),
                        os.getenv('WANDB_PROJECT', 'furcast215'), os.getenv('WANDB_SECRET_NAME', 'wandb-api-key'), a.legacy_min_year)


if __name__ == '__main__':
    main()
