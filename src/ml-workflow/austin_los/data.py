"""Only image names and CLI arguments: edit here when adding data arguments."""
from kfp import dsl

# Manually published images. Change these constants or publish the v2 tags again.
COLLECTOR_IMAGE = 'us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-collector:v2'
PROCESSOR_IMAGE = 'us-central1-docker.pkg.dev/ac215-508611/furcast215/austin-processor:v2'


@dsl.container_component
def data_collector(project: str, raw_uri: str, output_uri: dsl.OutputPath(str)):
    return dsl.ContainerSpec(
        image=COLLECTOR_IMAGE, command=['sh', '/app/docker-entrypoint.sh'],
        args=['cli.py', '--search', '--project', project, '--output-uri', raw_uri,
              '--output-path', output_uri])


@dsl.container_component
def data_processor(project: str, raw_uri: str, current_uri: str, combined_uri: str,
                   current_output_uri: dsl.OutputPath(str), combined_output_uri: dsl.OutputPath(str)):
    return dsl.ContainerSpec(
        image=PROCESSOR_IMAGE, command=['sh', '/app/docker-entrypoint.sh'],
        args=['cli.py', '--clean', '--project', project, '--raw-uri', raw_uri,
              '--current-uri', current_uri, '--combined-uri', combined_uri,
              '--current-output-path', current_output_uri,
              '--combined-output-path', combined_output_uri])
