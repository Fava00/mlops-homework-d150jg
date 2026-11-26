from hashlib import md5
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

import pandas as pd
import yaml


SOURCE = 'https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip'
DATA = Path('data/hour.csv')


def check_pointer(content, pointer):
    digest = md5(content).hexdigest()
    if digest != pointer['md5'] or len(content) != pointer['size']:
        raise ValueError(f'Dataset differs from the DVC pointer (MD5 {digest})')
    return digest


def main():
    pointer = yaml.safe_load(DATA.with_suffix('.csv.dvc').read_bytes())['outs'][0]
    if DATA.exists():
        digest = check_pointer(DATA.read_bytes(), pointer)
    else:
        with urlopen(SOURCE, timeout=30) as response:
            with ZipFile(BytesIO(response.read())) as archive:
                with archive.open('hour.csv') as source:
                    frame = pd.read_csv(source)
        content = frame.drop(columns=['instant', 'casual', 'registered']).to_csv(
            index=False, lineterminator='\n'
        ).encode('utf-8')
        digest = check_pointer(content, pointer)
        with DATA.open('xb') as output:
            output.write(content)
    print(f'{DATA} matches its DVC pointer (MD5 {digest})')


if __name__ == '__main__':
    main()
