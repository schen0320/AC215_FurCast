"""KFP orchestration only: each container calls its owning Austin task module."""
from kfp import dsl

PREPROCESS_CONFIG = '/app/src/data-processor/austin_los/configs/ms5.json'
VALIDATION_CONFIG = '/app/src/model-training/austin_los/configs/promotion.json'
IDS = '/app/src/model-training/austin_los/splits/test_ids_v1.csv'


@dsl.container_component
def collect_data(image: str, mode: str, revision: int, raw: dsl.Output[dsl.Dataset]):
    return dsl.ContainerSpec(image=str(image), command=['python', '-m', 'austin_los.ms5_task'],
        args=['--out', raw.path, '--mode', mode, '--revision', revision])


@dsl.container_component
def preprocess(image: str, mode: str, batch_month: str, as_of: str, evaluation_purpose: str,
               raw: dsl.Input[dsl.Dataset], prepared: dsl.Output[dsl.Dataset]):
    return dsl.ContainerSpec(image=str(image), command=['python', '-m', 'los_cox_data.ms5_task'],
        args=['--raw', raw.path, '--out', prepared.path, '--mode', mode, '--batch-month', batch_month,
              '--as-of', as_of, '--evaluation-purpose', evaluation_purpose, '--config', PREPROCESS_CONFIG, '--historical-ids', IDS])


@dsl.container_component
def train_models(image: str, prepared: dsl.Input[dsl.Dataset], candidate: dsl.Output[dsl.Model]):
    return dsl.ContainerSpec(image=str(image), command=['python', '-m', 'los_cox.retrain'],
        args=['--prepared', prepared.path, '--out', candidate.path])


@dsl.container_component
def validate_release(image: str, run_id: str, state_uri: str, incumbent_uri: str,
                     prepared: dsl.Input[dsl.Dataset], candidate: dsl.Input[dsl.Model],
                     evaluated: dsl.Output[dsl.Artifact]):
    return dsl.ContainerSpec(image=str(image), command=['python', '-m', 'los_cox_deploy.release'],
        args=['--prepared', prepared.path, '--candidate', candidate.path, '--out', evaluated.path, '--config', VALIDATION_CONFIG,
              '--state-uri', state_uri, '--incumbent-uri', incumbent_uri, '--run-id', run_id])


@dsl.container_component
def archive_release(image: str, uri: str, raw: dsl.Input[dsl.Dataset],
                    prepared: dsl.Input[dsl.Dataset], evaluated: dsl.Input[dsl.Artifact],
                    archived: dsl.Output[dsl.Artifact]):
    return dsl.ContainerSpec(image=str(image), command=['python', '-m', 'los_cox_deploy.archive_task'],
        args=['--raw', raw.path, '--prepared', prepared.path, '--evaluated', evaluated.path, '--out', archived.path, '--uri', uri])


@dsl.pipeline(name='furcast-austin-ms5')
def pipeline(image: str, run_id: str, state_uri: str, archive_uri: str,
             mode: str = 'simulated', batch_month: str = '', as_of: str = '',
             incumbent_uri: str = '', revision: int = 0, evaluation_purpose: str = 'promotion',
             training_cpu: str = '2', training_memory: str = '8Gi'):
    collect = collect_data(image=image, mode=mode, revision=revision)
    process = preprocess(image=image, mode=mode, batch_month=batch_month, as_of=as_of, evaluation_purpose=evaluation_purpose, raw=collect.outputs['raw'])
    train = train_models(image=image, prepared=process.outputs['prepared'])
    validate = validate_release(image=image, run_id=run_id, state_uri=state_uri, incumbent_uri=incumbent_uri,
                                prepared=process.outputs['prepared'], candidate=train.outputs['candidate'])
    archive = archive_release(image=image, uri=archive_uri, raw=collect.outputs['raw'],
                              prepared=process.outputs['prepared'], evaluated=validate.outputs['evaluated'])
    for task in (collect, process, train, validate, archive):
        task.set_caching_options(False).set_cpu_limit('2').set_memory_limit('8Gi')
        task.set_env_variable('OMP_NUM_THREADS', '2').set_env_variable('OPENBLAS_NUM_THREADS', '2')
    train.set_cpu_limit(training_cpu).set_memory_limit(training_memory)
