import json

from sarif.QualityCheckError import QualityCheckError

class CeTask:
    def __init__(self, obj):
        '''
        >>> CeTask({'task': {'status': 'IN_PROGRESS'}}).is_completed()
        False
        '''
        try:
            self.status = obj['task']['status']
            self.completed = self.status not in ('IN_PROGRESS', 'PENDING')
            self.analysis_id = obj['task'].get('analysisId')
        except:
            raise QualityCheckError(f'Could not parse compute engine task from json: {json.dumps(obj)}')

    def is_completed(self):
        return self.completed
    
    def get_quality_gate_status_url(self) -> str:
        if not self.analysis_id:
            raise QualityCheckError('Could not get quality gate status url: analysis id missing')
        return f'https://sonarcloud.io/api/qualitygates/project_status?analysisId={self.analysis_id}'