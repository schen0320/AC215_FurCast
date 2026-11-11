"""Read-only status/evidence for a submitted PipelineJob."""
import argparse
import json
import os
from pathlib import Path
from google.cloud import aiplatform


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job-id', required=True)
    p.add_argument('--project', default=os.getenv('PROJECT_ID'))
    p.add_argument('--region', default=os.getenv('REGION', 'us-central1'))
    p.add_argument('--output')
    a = p.parse_args()
    aiplatform.init(project=a.project, location=a.region)
    job = aiplatform.PipelineJob.get(a.job_id)
    result = {'pipeline_job': job.resource_name, 'state': job.state.name,
              'error': job.gca_resource.error.message,
              'tasks': [{'name': t.task_name, 'state': t.state.name,
                         'error': t.error.message} for t in job.gca_resource.job_detail.task_details]}
    print(json.dumps(result, indent=2))
    if a.output:
        path = Path(a.output); path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
