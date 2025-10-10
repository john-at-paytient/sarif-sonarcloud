#!/usr/bin/env python

import json
import os
import time

from sarif.CeTask import CeTask
from sarif.QualityCheckError import QualityCheckError
from sarif.ReportTask import ReportTask
from sarif.SonarCloudClient import SonarCloudClient

DEFAULT_TIMEOUT_SECONDS:int = 300
POLL_INTERVAL_SECONDS:int = 5


def get_file_path(components, file_key:str) -> str | None:
    return next((item['path'] for item in components if item['key'] == file_key), None)


def to_artifact(component):
    return {
        'location': {
            'uri': component['path'],
            'uriBaseId': '%SRCROOT%'
        }
    }


def to_artifacts(components):
    files_component = filter(lambda c: c['qualifier'] == 'FIL', components)
    return [to_artifact(issue) for issue in files_component]


def to_level(severity:str) -> str:
    severity_to_level = {
        'INFO': 'note',
        'MINOR': 'note',
        'MAJOR': 'warning',
        'CRITICAL': 'error',
        'BLOCKER': 'error'
    }
    return severity_to_level.get(severity, 'error')


def to_rule(rule):
    return {
        'id': rule['key'],
        'name': rule['key'],
        'shortDescription': {
            'text': rule['name']
        },
        'fullDescription': {
            'text': rule['name']
        },
        'help': {
            'text': rule['mdDesc']
        },
        'properties': {
            'tags': rule['sysTags']
        },
        'defaultConfiguration': {
            'level': to_level(rule['severity'])
        },
    }


def to_rules(client, issues):
    return [to_rule(client.get_rule(rule['key'])) for rule in issues]


def region(issue):
    return {
        'startLine': issue['textRange']['startLine'],
        'endLine': issue['textRange']['endLine'],
        'startColumn': issue['textRange']['startOffset'] + 1,
        'endColumn': issue['textRange']['endOffset'] + 1
    }


def to_flow(flow, components, index):
    return {
        'location': {
            'id': index + 1,
            'physicalLocation': {
                'region': region(flow),
                'artifactLocation': {
                    'uriBaseId': '%SRCROOT%',
                    'uri': get_file_path(components, flow['component'])
                }
            },
            'message': {
                'text': flow.get('msg', "")
            }
        }
      }


def has_multi_location(issue):
    return 'flows' in issue and len(issue['flows']) > 0


def create_multi_locations(issue, components):
    return [to_flow(flow, components, i) for i, flow in enumerate(reversed(issue['flows'][0]['locations']))]


def to_location(issue, components):
    file_uri = next((item['path'] for item in components if item['key'] == issue['component']), None)
    return {
        'physicalLocation': {
            'artifactLocation': {
                'uri': file_uri,
                'uriBaseId': '%SRCROOT%'
            },
            'region': region(issue)
        }
    }


def to_result(client:SonarCloudClient, issue, components):
    line:bytes = client.get_line_content(issue['component'], issue['textRange']['startLine'])
    result = {
        'ruleId': issue['rule'],
        'message': {
            'text': issue['message']
        },
        'locations': [to_location(issue, components)],
        'partialFingerprints': {
            'primaryLocationLineHash': str(hash(line))
        }
    }

    if has_multi_location(issue):
        multi_locations = create_multi_locations(issue, components)
        result['codeFlows'] = [{
            'threadFlows': [{
                'locations': multi_locations
            }]
        }]

    return result


def issue_has_location(issue, components):
    component = next((file for file in components if file['key'] == issue['component']), None)

    return component and 'path' in component and 'textRange' in issue


def to_results(client, issues):
    return [to_result(client, issue, issues['components']) for issue in issues['issues'] if issue_has_location(issue, issues['components'])]


def create_report(client, scanner_report):
    issues = client.get_issues(scanner_report.project_key)

    artifacts = to_artifacts(issues['components'])
    return {
        '$schema': 'https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/sarif-schema-2.1.0.json',
        'version': '2.1.0',
        'runs': [{
            'tool': {
                'driver': {
                    'name': 'SonarCloud',
                    'organization': 'SonarSource',
                    'rules': to_rules(client, issues['rules'])
                }
              },
            'artifacts': artifacts,
            'results': to_results(client, issues),
            'newlineSequences': ['\r\n', '\n', 'â€¨', 'â€©'],
            'columnKind': 'utf16CodeUnits'
        }]
    }


def compute_max_retry_count(poll_interval_seconds:int, timeout_seconds:int) -> int:
    return timeout_seconds // poll_interval_seconds

def create_ce_task_getter(client:SonarCloudClient, ce_task_url:str):
    return lambda: client.get_ce_task(ce_task_url)

def wait_for_completed_ce_task(ce_task_getter, max_retry_count:int, poll_interval_seconds:int=POLL_INTERVAL_SECONDS):
    for _ in range(1 + max_retry_count):
        ce_task = ce_task_getter()
        if ce_task.is_completed():
            return ce_task

        print('.', end='')

        time.sleep(poll_interval_seconds)

    raise QualityCheckError('Compute engine task did not complete within time')

def get_required_variable(name:str) -> str:
    value = os.getenv(name)
    if not (value := os.getenv(name)) or not (value := value.strip()):
        raise Exception(f'{name} variable missing.')
    return value

def main():
    sonar_token:str = get_required_variable('SONAR_TOKEN')
    report_path:str  = os.getenv('REPORT_PATH', './.scannerwork/report-task.txt').strip()
    timeout_seconds:int = int(os.getenv('SONAR_QUALITY_GATE_TIMEOUT', DEFAULT_TIMEOUT_SECONDS))

    scanner_report:ReportTask = ReportTask(report_path)

    client:SonarCloudClient = SonarCloudClient(sonar_token, scanner_report)

    max_retry_count = compute_max_retry_count(POLL_INTERVAL_SECONDS, timeout_seconds)
    ce_task = wait_for_completed_ce_task(create_ce_task_getter(client, scanner_report.ce_task_url), max_retry_count)

    quality_gate_status_url = ce_task.get_quality_gate_status_url()
    quality_gate_status = client.get_quality_gate_status(quality_gate_status_url)

    if quality_gate_status.status == 'OK' or quality_gate_status.status == 'ERROR':

        with open('sonarcloud-output.sarif.json', 'w') as output:
            output.write(json.dumps(create_report(client, scanner_report), indent=2))
    else:
        print('SC failed to process report. Aborting.')


if __name__ == '__main__':
    main()
