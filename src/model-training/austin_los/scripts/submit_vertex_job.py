"""Submit los-cox-train as a Vertex AI custom job (dev-only helper; not installed in the training image).

  set -a; source config/gcp.env; set +a
  uv run python scripts/submit_vertex_job.py --image $IMG --model cox_cs --config configs/cox_cs.yaml \
      --data-uri gs://ac215-furcast/processed/austin_los/current_competing/v1 --run-name cox_cs-v1-vertex

The container receives only PROJECT_ID, WANDB_ENTITY, WANDB_PROJECT and WANDB_SECRET_NAME; the W&B key is read
inside the job from Secret Manager with the job's service account. --config/--data-uri/--output-uri are passed
through unchanged; relative --config paths resolve inside the image (/app/src/model-training/austin_los).
"""
import argparse
import os
import sys

PASS_ENV = ('PROJECT_ID', 'WANDB_ENTITY', 'WANDB_PROJECT', 'WANDB_SECRET_NAME')


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--image', required=True, help='training image URI (from scripts/build_push.sh)')
    p.add_argument('--model', required=True,
                   help='model key; must be a key of los_cox.models.MODEL_REGISTRY (validated inside the job)')
    p.add_argument('--config', required=True, help='config path inside the image (e.g. configs/cox_cs.yaml) or gs://')
    p.add_argument('--data-uri', required=True)
    p.add_argument('--output-uri', default=None, help='default: $DATA_BUCKET/models/austin_los')
    p.add_argument('--run-name', default=None)
    p.add_argument('--seed', type=int, default=None)
    p.add_argument('--legacy-min-year', default=None,
                   help="passed to los-cox-train; omit to use legacy_min_year from the config inside the image "
                        "(e.g. 2020, or 'null' to keep all legacy rows)")
    p.add_argument('--machine-type', default='n1-standard-4')
    p.add_argument('--staging-bucket', default=None, help='default: $DATA_BUCKET/vertex-staging')
    p.add_argument('--display-name', default=None)
    return p.parse_args(argv)


def require_env(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f'{name} is not set; run: set -a; source config/gcp.env; set +a')
    return value


def build_train_args(args, output_uri):
    """Arguments forwarded to los-cox-train inside the container (optional flags only when given)."""
    train_args = ['--model', args.model, '--config', args.config, '--data-uri', args.data_uri,
                  '--output-uri', output_uri]
    if args.run_name:
        train_args += ['--run-name', args.run_name]
    if args.seed is not None:
        train_args += ['--seed', str(args.seed)]
    if args.legacy_min_year is not None:
        value = str(args.legacy_min_year).strip()
        if value.lower() not in ('null', 'none') and not value.isdigit():
            raise SystemExit(f"--legacy-min-year must be a year or 'null', got {value!r}")
        train_args += ['--legacy-min-year', value]
    return train_args


def main(argv=None):
    args = parse_args(argv)
    from google.cloud import aiplatform

    project, region = require_env('PROJECT_ID'), require_env('REGION')
    service_account, bucket = require_env('SERVICE_ACCOUNT'), require_env('DATA_BUCKET').rstrip('/')
    env = [{'name': k, 'value': require_env(k)} for k in PASS_ENV]
    output_uri = args.output_uri or f'{bucket}/models/austin_los'
    staging = args.staging_bucket or f'{bucket}/vertex-staging'

    train_args = build_train_args(args, output_uri)

    aiplatform.init(project=project, location=region, staging_bucket=staging)
    job = aiplatform.CustomJob(
        display_name=args.display_name or f'austin-los-{args.run_name or args.model}',
        worker_pool_specs=[{
            'machine_spec': {'machine_type': args.machine_type},
            'replica_count': 1,
            'container_spec': {'image_uri': args.image, 'args': train_args, 'env': env},
        }],
        labels={'project': 'furcast', 'task': 'austin_los', 'model': args.model.lower().replace('_', '-')},
    )
    print(f'[vertex] image={args.image}\n[vertex] args={" ".join(train_args)}\n[vertex] env={[e["name"] for e in env]}')
    # submit() returns once the job exists; run(sync=False) would keep this process alive until the job ends.
    job.submit(service_account=service_account)
    job_id = job.resource_name.rsplit('/', 1)[-1]
    print(f'[vertex] resource: {job.resource_name}')
    print(f'[vertex] console:  https://console.cloud.google.com/vertex-ai/locations/{region}/training/{job_id}'
          f'/cpu?project={project}')
    return job


if __name__ == '__main__':
    main()
