"""Thin Weights & Biases wrapper. No key is ever written to disk or to the run config.

Key source: WANDB_API_KEY if set, otherwise Secret Manager
projects/$PROJECT_ID/secrets/$WANDB_SECRET_NAME/versions/latest (set only in this process's environment).
"""
import os
import subprocess

import wandb


def git_sha():
    if os.environ.get('GIT_SHA'):
        return os.environ['GIT_SHA']
    try:
        return subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'


def _ensure_api_key():
    if os.environ.get('WANDB_API_KEY'):
        return 'env'
    project, secret = os.environ.get('PROJECT_ID'), os.environ.get('WANDB_SECRET_NAME')
    if not (project and secret):
        raise RuntimeError('WANDB_API_KEY not set and PROJECT_ID/WANDB_SECRET_NAME missing for Secret Manager '
                           '(source config/gcp.env, or pass --no-wandb)')
    from google.cloud import secretmanager
    client = secretmanager.SecretManagerServiceClient()
    name = f'projects/{project}/secrets/{secret}/versions/latest'
    os.environ['WANDB_API_KEY'] = client.access_secret_version(name=name).payload.data.decode('utf-8').strip()
    return 'secret_manager'


def run_tags(model, extra_tags=(), vertex_job_id=None, env=None):
    """W&B tags for a training run.

    Explicit wandb.init(tags=...) makes W&B ignore WANDB_TAGS, so callers that need their own tags (for example a
    pipeline) set WANDB_EXTRA_TAGS (comma-separated); they are appended here. Order is kept, duplicates dropped.
    """
    env = os.environ if env is None else env
    extra_env = [t.strip() for t in env.get('WANDB_EXTRA_TAGS', '').split(',') if t.strip()]
    too_long = [t for t in extra_env if len(t) > 64]
    if too_long:
        raise ValueError(f'W&B tags must be at most 64 characters: {too_long}')
    tags = ['austin_los', model, *extra_tags, 'vertex' if vertex_job_id else 'local', *extra_env]
    return list(dict.fromkeys(tags))


def start_run(args, cfg, enabled, extra_config=None, extra_tags=()):
    """Start a W&B run (or a disabled no-op run). `cfg` holds hyperparameters; extra_config the run metadata."""
    config = {'model': args.model, 'seed': args.seed, 'data_uri': args.data_uri, 'git_sha': git_sha(),
              'eval_test': bool(args.eval_test), 'vertex_job_id': os.getenv('CLOUD_ML_JOB_ID'),
              **cfg, **(extra_config or {})}
    if not enabled:
        return wandb.init(mode='disabled', config=config)
    tags = run_tags(args.model, extra_tags, config['vertex_job_id'])
    source = _ensure_api_key()
    print(f'[wandb] API key from {source}')
    return wandb.init(entity=os.environ.get('WANDB_ENTITY'), project=os.environ.get('WANDB_PROJECT'),
                      job_type='train', group=args.model, name=args.run_name,
                      tags=tags, config=config)


def log_metrics(run, metrics, prefix):
    prefixed = {f'{prefix}/{k}': v for k, v in metrics.items()}
    run.log(prefixed)
    run.summary.update(prefixed)


def log_figure(run, key, fig):
    import matplotlib.pyplot as plt
    run.log({key: wandb.Image(fig)})
    plt.close(fig)


def log_table(run, key, df):
    run.log({key: wandb.Table(dataframe=df.reset_index(drop=True))})


def log_model_dir(run, local_dir, name, metadata):
    """Log the saved model directory as a W&B model artifact (skipped for disabled runs)."""
    if run.disabled:
        return None
    artifact = wandb.Artifact(name=name, type='model', metadata=metadata)
    artifact.add_dir(str(local_dir))
    return run.log_artifact(artifact)
