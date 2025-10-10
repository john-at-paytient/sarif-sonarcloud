import re
import requests
import urllib.parse

from requests.auth import HTTPBasicAuth

from sarif.CeTask import CeTask
from sarif.QualityGateStatus import QualityGateStatus
from sarif.ReportTask import ReportTask

class SonarCloudClient:
    def __init__(self, sonar_token:str, scanner_report:ReportTask):
        self.sonar_token:str = sonar_token
        self.organization:str = scanner_report.organization
        self.pr = self._extract_pr(scanner_report.dashboard_url)

    @staticmethod
    def _extract_pr(dashboard_url:str) -> str | None:
        match = re.search(rf'.*pullRequest=(.*)', dashboard_url)
        if match:
            return str(match.group(1))
        return None

    def _get_as_string(self, url:str, error_message_prefix:str) -> bytes:
        req:requests.Response = requests.get(url, auth=HTTPBasicAuth(self.sonar_token, ''))
        if req.status_code != 200:
            try:
                errors_as_dict = req.json()
                errors_summary = '; '.join([e['msg'] for e in errors_as_dict['errors']])
                raise Exception(f'{error_message_prefix}: {errors_summary}')
            except:
                content = req.content
                raise Exception(f'{error_message_prefix}: {content}')

        return req.content

    def _get_response_as_dict(self, url:str, error_message_prefix:str) -> dict:
        req = requests.get(url, auth=HTTPBasicAuth(self.sonar_token, ''))
        if req.status_code != 200:
            try:
                errors_as_dict = req.json()
                errors_summary = '; '.join([e['msg'] for e in errors_as_dict['errors']])
                raise Exception(f'{error_message_prefix}: {errors_summary}')
            except:
                content = req.content
                raise Exception(f'{error_message_prefix}: {content}')

        return req.json()

    def get_ce_task(self, url:str) -> CeTask:
        return CeTask(self._get_response_as_dict(url, 'Could not fetch compute engine task'))

    def get_issues(self, project:str) -> dict:
        url = f'https://sonarcloud.io/api/issues/search?organization={self.organization}&projects={project}&additionalFields=rules&resolved=false'

        if self.pr is not None:
            print(f'Loading issues from PR #{self.pr}')
            url += f'&pullRequest={self.pr}'
        else:
            print('Loading issues from master')

        return self._get_response_as_dict(url, 'Could not fetch issue list')

    def get_quality_gate_status(self, url:str) -> QualityGateStatus:
        return QualityGateStatus(self._get_response_as_dict(url, 'Could not fetch quality gate status'))

    def get_rule(self, rule_key:str):
        url = f'https://sonarcloud.io/api/rules/search?organization={self.organization}&rule_key={rule_key}'
        return self._get_response_as_dict(url, f'Could not fetch rule {rule_key}')['rules'][0]

    def get_line_content(self, file:str, line:int) -> bytes:
        url = f'https://sonarcloud.io/api/sources/raw?key={urllib.parse.quote_plus(file)}'
        if self.pr is not None:
            url += f'&pullRequest={self.pr}'
        res = self._get_as_string(url, f'Could not fetch line {line} of file {file}')
        return res.splitlines()[line - 1]