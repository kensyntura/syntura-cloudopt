import os
from pathlib import Path


def data_root():
    configured = os.environ.get('CLOUDOPT_DATA_ROOT')
    if not configured:
        return Path(__file__).resolve().parents[2] / 'data'
    path = Path(configured)
    if not path.is_absolute():
        raise RuntimeError('CLOUDOPT_DATA_ROOT must be an absolute path')
    return path.resolve()
