from pandera.typing import Series
import pandera.pandas as pa

# Predictor columnbs allowed only, this prevents the target from reaching the model.
class ModelInput(pa.DataFrameModel):
    season: Series[int] = pa.Field(ge=1, le=4)
    yr: Series[int] = pa.Field(ge=0, le=1)
    mnth: Series[int] = pa.Field(ge=1, le=12)
    hr: Series[int] = pa.Field(ge=0, le=23)
    holiday: Series[int] = pa.Field(ge=0, le=1)
    weekday: Series[int] = pa.Field(ge=0, le=6)
    workingday: Series[int] = pa.Field(ge=0, le=1)
    weathersit: Series[int] = pa.Field(ge=1, le=4)
    temp: Series[float] = pa.Field(ge=0, le=1)
    atemp: Series[float] = pa.Field(ge=0, le=1)
    hum: Series[float] = pa.Field(ge=0, le=1)
    windspeed: Series[float] = pa.Field(ge=0, le=1)

    class Config:
        strict = True


class Ingestion(ModelInput):
    dteday: Series[str] = pa.Field(str_matches=r'^\d{4}-\d{2}-\d{2}$')
    cnt: Series[int] = pa.Field(ge=0, le=2000)

    @pa.check('dteday')
    def valid_date(cls, series):
        import pandas as pd
        return pd.to_datetime(series, format='%Y-%m-%d', errors='coerce').notna()
