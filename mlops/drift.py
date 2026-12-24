"""Compare feature distributions with Evidently and explicit standardized shifts."""
import argparse
import json
from pathlib import Path
import pandas as pd
from evidently.report import Report
from evidently.metric_preset import DataDriftPreset
from mlops.generate import FEATURES

def compare(reference,current,output):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    ref=pd.read_csv(reference)[FEATURES].dropna()
    cur=pd.read_csv(current)[FEATURES].dropna()
    if len(ref)<20 or len(cur)<20:raise ValueError('At least 20 rows per dataset')
    report=Report(metrics=[DataDriftPreset()])
    report.run(reference_data=ref,current_data=cur)
    report.save_html(str(output/'evidently.html'))
    report.save_json(str(output/'evidently.json'))
    checks={}
    for feature in FEATURES:
        sd=float(ref[feature].std(ddof=0));diff=abs(float(cur[feature].mean()-ref[feature].mean()))
        score=diff/sd if sd>1e-12 else (0.0 if diff<1e-12 else None)
        checks[feature]={'mean_reference':float(ref[feature].mean()),'mean_current':float(cur[feature].mean()),
                   'standardized_mean_shift':score,'alert':score is None or score>0.5}
    tmp=output/'statistics.json.tmp'
    tmp.write_text(json.dumps(checks,indent=2))
    tmp.replace(output/'statistics.json')
    return checks

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('reference');parser.add_argument('current')
    parser.add_argument('--output',default='mlops/artifacts/drift')
    args=parser.parse_args();print(compare(args.reference,args.current,args.output))
