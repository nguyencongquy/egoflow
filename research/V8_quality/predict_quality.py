"""Replay saved cross-fitted models on features alone. Never edit labels."""
from pathlib import Path
import re
import joblib
import pandas as pd

root = Path(__file__).resolve().parent
def score(rows):
    df = rows.reset_index(drop=True)
    result = df[['case','task','i','tag','log']].copy()
    if df.log.isna().any():
        raise ValueError("Missing driving log")
    for log, group in df.groupby('log'):
        if not re.fullmatch('[a-f0-9]{32}',log):
            raise ValueError("Invalid log")
        # Only load locally trained, trusted artifacts.
        model = joblib.load(root/'models'/f'{log}.joblib')
        names = list(model.feature_names_in_)
        assert all(name.startswith('x_') for name in names)
        result.loc[group.index,'risk'] = 1-model.predict_proba(group[names])[:,1]
    return result.sort_values('risk',ascending=False)

if __name__ == '__main__':
    rows = pd.concat([pd.read_csv(root/f'{part}.csv',dtype={'case':str},
        usecols=lambda c:c.startswith('x_') or c in ['case','task','i','log','tag']) for part in '0XZ'])
    score(rows[rows.tag=='old']).to_csv(root/'review_queue.csv',index=False)
