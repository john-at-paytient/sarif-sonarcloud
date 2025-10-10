import re

class ReportTask:
    def __init__(self, path):
        with open(path, 'r') as file:
            content = file.read()
            self.organization = self._extract_property('organization', content)
            self.project_key = self._extract_property('projectKey', content)
            self.task_id = self._extract_property('ceTaskId', content)
            self.ce_task_url = self._extract_property('ceTaskUrl', content)
            self.dashboard_url = self._extract_property('dashboardUrl', content)

    @staticmethod
    def _extract_property(key, scanner_report):
        match = re.search(rf'{key}=(.*)', scanner_report)
        if match:
            return match.group(1)

        raise Exception(f'Could not find property {key} from scanner report')