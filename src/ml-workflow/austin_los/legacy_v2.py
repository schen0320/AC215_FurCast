"""Austin v2: Data Collector → Data Processor → Model Training."""
import argparse
import json
import os
from pathlib import Path
from kfp import compiler, dsl
from data import data_collector, data_processor
from model import model_training

# Manually publish this image using model-training/austin_los/docker-build-push.sh.
TRAINING_IMAGE = 'us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-trainer-runtime:v2'


@dsl.pipeline(name='furcast-austin-v2')
def pipeline(project: str, region: str, service_account: str,
             raw_uri: str, current_uri: str, combined_uri: str, package_uri: str, model_uri: str,
             training_image: str = TRAINING_IMAGE, model: str = 'cox_cs', seed: int = 42,
             config: str = '', machine_type: str = 'n1-standard-4',
             wandb_entity: str = 'furcast215', wandb_project: str = 'furcast215',
             wandb_secret: str = 'wandb-api-key', legacy_min_year: str = ''):
    collect = data_collector(project=project, raw_uri=raw_uri).set_display_name('Data Collector')
    process = data_processor(project=project, raw_uri=collect.outputs['output_uri'],
                             current_uri=current_uri, combined_uri=combined_uri).set_display_name('Data Processor').after(collect)
    process.set_cpu_limit('4').set_memory_limit('16Gi')
    model_training(project=project, region=region, service_account=service_account,
                   image=training_image, package_uri=package_uri,
                   data_uri=process.outputs['current_output_uri'],
                   combined_data_uri=process.outputs['combined_output_uri'], model_uri=model_uri,
                   model=model, seed=seed, config=config, machine_type=machine_type,
                   wandb_entity=wandb_entity, wandb_project=wandb_project,
                   wandb_secret=wandb_secret, legacy_min_year=legacy_min_year).set_display_name('Model Training').after(process)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pipeline', action='store_true', required=True)
    p.add_argument('--compile-only', action='store_true')
    p.add_argument('--output', default='/workspace/pipeline.yaml' if Path('/workspace').exists() else 'outputs/austin-v2/pipeline.yaml')
    p.add_argument('--project', default=os.getenv('PROJECT_ID', 'ac215-508611'))
    p.add_argument('--region', default=os.getenv('REGION', 'us-central1'))
    p.add_argument('--service-account', default=os.getenv('SERVICE_ACCOUNT', 'furcast-ml@ac215-508611.iam.gserviceaccount.com'))
    p.add_argument('--bucket', default=os.getenv('DATA_BUCKET', 'gs://ac215-furcast'))
    p.add_argument('--training-image', default=TRAINING_IMAGE)
    p.add_argument('--model', choices=['km_baseline', 'cox_cs', 'lgbm'], default='cox_cs')
    p.add_argument('--legacy-min-year', default='')
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--config', default='')
    p.add_argument('--machine-type', default='n1-standard-4')
    a = p.parse_args(argv)
    target = Path(a.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    compiler.Compiler().compile(pipeline, package_path=str(target))
    if a.compile_only:
        print('Compiled ' + str(target) + '; no cloud job submitted.')
        return
    from google.cloud import aiplatform
    root = a.bucket.rstrip('/') + '/austin/v2'
    params = dict(project=a.project, region=a.region, service_account=a.service_account,
                  raw_uri=root+'/raw.zip', current_uri=root+'/current/clean.zip',
                  combined_uri=root+'/combined/clean.zip',
                  package_uri=root+'/code/austin-los-trainer.tar.gz', model_uri=root+'/model/'+a.model,
                  training_image=a.training_image, model=a.model, seed=a.seed,
                  config=a.config, machine_type=a.machine_type, legacy_min_year=a.legacy_min_year,
                  wandb_entity=os.getenv('WANDB_ENTITY', 'furcast215'),
                  wandb_project=os.getenv('WANDB_PROJECT', 'furcast215'),
                  wandb_secret=os.getenv('WANDB_SECRET_NAME', 'wandb-api-key'))
    aiplatform.init(project=a.project, location=a.region)
    # Vertex assigns a unique execution ID; data, code and model paths remain fixed v2.
    job = aiplatform.PipelineJob(display_name='austin-v2', template_path=str(target),
                                pipeline_root=root+'/pipeline', parameter_values=params,
                                enable_caching=False)
    record = {'parameters': params, 'status': 'running'}
    try:
        job.submit(service_account=a.service_account)
        record['pipeline_job'] = job.resource_name
        job.wait()
        record['status'] = 'succeeded'
    except Exception as error:
        record.update(status='failed', error=str(error))
        raise
    finally:
        (target.parent/'run-v2.json').write_text(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
