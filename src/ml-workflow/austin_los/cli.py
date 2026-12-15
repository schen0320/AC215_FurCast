"""Compile/submit the Austin MS5 DAG; --legacy-v2 explicitly selects the old DAG."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import uuid


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--legacy-v2' in argv:
        from legacy_v2 import main as legacy
        argv.remove('--legacy-v2')
        return legacy(argv)
    from kfp import compiler
    from pipeline_ms5 import pipeline
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pipeline', action='store_true', required=True)
    parser.add_argument('--compile-only', action='store_true')
    parser.add_argument('--output', type=Path, default=Path('outputs/austin-ms5/pipeline.yaml'))
    parser.add_argument('--image', default='austin-ms5:local', help='Submission requires a published image@sha256:digest')
    parser.add_argument('--project')
    parser.add_argument('--region', default='us-central1')
    parser.add_argument('--service-account')
    parser.add_argument('--gcs-prefix', help='Existing gs://bucket/austin/ms5 prefix; no bucket creation')
    parser.add_argument('--mode', choices=['real', 'simulated'], default='simulated')
    parser.add_argument('--evaluation-purpose', choices=['promotion', 'historical-replay'], default='promotion')
    parser.add_argument('--batch-month', default='')
    parser.add_argument('--as-of', default='')
    parser.add_argument('--incumbent-uri', default='')
    parser.add_argument('--revision', type=int, default=0)
    parser.add_argument('--training-cpu', choices=['2', '4', '8', '16'], default='2')
    parser.add_argument('--training-memory', default='8Gi')
    parser.add_argument('--async', dest='asynchronous', action='store_true',
                        help='Save the cloud job identity and return without waiting for training')
    args = parser.parse_args(argv)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    compiler.Compiler().compile(pipeline, package_path=str(args.output))
    if args.compile_only:
        print(f'Compiled {args.output}; no image push or cloud job submitted.')
        return
    if not all((args.project, args.service_account, args.gcs_prefix)):
        parser.error('submission requires project, service-account and existing gcs-prefix')
    if not re.search(r'@sha256:[0-9a-f]{64}$', args.image):
        parser.error('submission requires immutable image@sha256:digest')
    # Validate syntax without creating an ADC client during compilation.
    if not args.gcs_prefix.startswith('gs://'):
        parser.error('gcs-prefix must start with gs://')
    from google.cloud import aiplatform
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
    root = args.gcs_prefix.rstrip('/') + '/' + args.mode
    if args.evaluation_purpose == 'historical-replay':
        root += '-historical-replay'
    parameters = dict(evaluation_purpose=args.evaluation_purpose, image=args.image, run_id=run_id, state_uri=root,
        archive_uri=root + '/runs/' + run_id, mode=args.mode, batch_month=args.batch_month,
        as_of=args.as_of, incumbent_uri=args.incumbent_uri, revision=args.revision,
        training_cpu=args.training_cpu, training_memory=args.training_memory)
    aiplatform.init(project=args.project, location=args.region)
    job = aiplatform.PipelineJob(display_name='austin-ms5', template_path=str(args.output),
        pipeline_root=root + '/pipeline', parameter_values=parameters, enable_caching=False)
    job.submit(service_account=args.service_account)
    (args.output.parent / f'{run_id}.json').write_text(json.dumps({'job': job.resource_name,
        'parameters': parameters, 'production_deployed': False}, indent=2))
    print(f'Vertex job: {job.resource_name}', flush=True)
    if not args.asynchronous:
        job.wait()


if __name__ == '__main__':
    main()
