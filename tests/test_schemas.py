import pandas as pd
import pandera.pandas as pa
import pytest

from mlops_project.schemas import Ingestion, ModelInput


def valid_row():
    return {'dteday': '2012-07-01', 'season': 3, 'yr': 1, 'mnth': 7,
            'hr': 12, 'holiday': 0, 'weekday': 0, 'workingday': 0,
            'weathersit': 1, 'temp': 0.5, 'atemp': 0.5, 'hum': 0.5,
            'windspeed': 0.2, 'cnt': 100}


def test_ingestion_rejects_invalid_hour_and_extra_column():
    row = valid_row()
    row['hr'] = 24
    row['extra'] = 1
    with pytest.raises(pa.errors.SchemaErrors):
        Ingestion.validate(pd.DataFrame([row]), lazy=True)


def test_model_input_rejects_target_leakage():
    row = valid_row()
    row.pop('dteday')
    with pytest.raises(pa.errors.SchemaErrors):
        ModelInput.validate(pd.DataFrame([row]), lazy=True)
    row.pop('cnt')
    ModelInput.validate(pd.DataFrame([row]), lazy=True)
