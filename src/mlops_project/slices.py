import math

import numpy as np
from sklearn.metrics import mean_absolute_error, root_mean_squared_error


def calculate_slices(frame, predictions, definitions):
    results = []
    for axis, definition in definitions.items():
        for group, values in definition['groups'].items():
            mask = frame[definition['column']].isin(values).to_numpy()
            actual = frame['cnt'].to_numpy()[mask]
            predicted = np.asarray(predictions)[mask]
            n = len(actual)
            results.append({
                'axis': axis, 'group': group, 'n': n,
                'target_min': float(actual.min()) if n else None,
                'target_max': float(actual.max()) if n else None,
                'target_std': float(np.std(actual, ddof=1)) if n > 1 else None,
                'mae': float(mean_absolute_error(actual, predicted)) if n else None,
                'rmse': float(root_mean_squared_error(actual, predicted)) if n else None,
            })
    working = {x['group']: x['mae'] for x in results if x['axis'] == 'workingday'}
    a, b = working.get('working_day'), working.get('non_working_day')
    gap = abs(a - b) if a is not None and b is not None and math.isfinite(a) and math.isfinite(b) else None
    return {'slices': results, 'group_gap': {'axis': 'workingday', 'metric': 'mae', 'absolute_gap': gap}}
