"""Shared submission function: standalone CLI and KFP wrap this same function."""

def submit_training(project: str, region: str, service_account: str,
                    image: str, package_uri: str, data_uri: str, model_uri: str,
                    model: str = 'cox_cs', seed: int = 42,
                    machine_type: str = 'n1-standard-4', config: str = '',
                    wandb_entity: str = 'furcast215', wandb_project: str = 'furcast215',
                    wandb_secret: str = 'wandb-api-key', legacy_min_year: str = '',
                    combined_data_uri: str = '') -> str:
    if model not in ('cox_cs', 'km_baseline', 'lgbm'):
        raise ValueError('Unsupported model: ' + model)
    # Pipeline supplies both URIs; standalone callers may supply one explicit dataset.
    if combined_data_uri and model == 'lgbm':
        data_uri = combined_data_uri
    print('Training ' + model + ' with ' + data_uri)
    from google.cloud import aiplatform
    from urllib.parse import urlparse
    # Use the source package's bucket for Vertex-managed staging artifacts.
    staging_bucket = 'gs://' + urlparse(package_uri).netloc + '/vertex-staging'
    aiplatform.init(project=project, location=region, staging_bucket=staging_bucket)
    args = ['--package-uri', package_uri, '--model', model,
            '--config', config or 'configs/' + model + '.yaml',
            '--data-uri', data_uri, '--output-uri', model_uri, '--flat-output',
            '--run-name', 'austin-v2', '--seed', str(seed)]
    if legacy_min_year:
        args += ['--legacy-min-year', legacy_min_year]
    job = aiplatform.CustomJob(
        display_name='austin-v2-' + model,
        worker_pool_specs=[{
            'machine_spec': {'machine_type': machine_type}, 'replica_count': 1,
            'container_spec': {
                'image_uri': image,
                'command': ['python', '/app/package_runner.py'], 'args': args,
                'env': [{'name': k, 'value': v} for k, v in {
                    'PROJECT_ID': project, 'WANDB_ENTITY': wandb_entity,
                    'WANDB_PROJECT': wandb_project, 'WANDB_SECRET_NAME': wandb_secret,
                    'WANDB_EXTRA_TAGS': 'pipeline,furcast-austin-ml',
                }.items()],
            },
        }],
    )
    job.run(service_account=service_account, sync=True)
    print('Completed CustomJob: ' + job.resource_name)
    return model_uri
