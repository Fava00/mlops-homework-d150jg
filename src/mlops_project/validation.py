import json
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from .schemas import Ingestion


def validate():
    report = Path('reports/validation.json')
    report.parent.mkdir(parents=True, exist_ok=True)
    try:
        frame = pd.read_csv('data/hour.csv')
        Ingestion.validate(frame, lazy=True)
        verdict = {'status': 'pass', 'rows': len(frame), 'errors': []}
    except (pa.errors.SchemaErrors, pa.errors.SchemaError, ValueError, OSError) as exc:
        verdict = {'status': 'fail', 'errors': [str(exc)]}
    report.write_text(json.dumps(verdict, indent=2, ensure_ascii=True) + '\n', encoding='utf-8', newline='\n')
    print(f"Data validation: {verdict['status']}")
    if verdict['status'] == 'fail':
        raise SystemExit(1)
