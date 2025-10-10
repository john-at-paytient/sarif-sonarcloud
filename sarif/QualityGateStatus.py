import json

from sarif.QualityCheckError import QualityCheckError

class QualityGateStatus:
    def __init__(self, obj):
        try:
            self.status = obj['projectStatus']['status']
        except:
            raise QualityCheckError(f'Could not parse quality gate status from json: {json.dumps(obj)}')