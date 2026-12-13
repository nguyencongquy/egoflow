"""Conservative offline proposals. Requires explicit review. Never overwrites any prior."""
import numpy as np
from policy import support,delta

def select(baseline,proposals,scan,cat):
    out=dict(baseline)
    if not cat.startswith('vehicle'):return out
    length=8 if 'bus' in cat else 3.5 if 'truck' in cat else 2.4
    for i,x in proposals.items():
        if baseline.get(i) is not None or x is None:continue
        if x[1][1]<length:continue
        if support(x,scan(i,x)).sum()<50:continue
        # Adjacent proposals must also support visible body direction.
        if not any(y and delta(x,y)[1]<15 and delta(x,y)[0]<8 for y in (proposals.get(i-1),proposals.get(i+1))):continue
        out[i]=x
    return out
