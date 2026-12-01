"""Check the Website owner's admitted counterfactual trace, without replaying its selector."""
import argparse
import json
import math
from pathlib import Path


def check(rows):
    counts={"eligible":0,"provider":0,"fallback":0}
    seen=set()
    for row in rows:
        key=tuple(row[k] for k in ("game","player","category","batch","corrected_input_version"))
        if key in seen or row["category"]=="anytime_td" or not row["base_source_binding"] or not row["factor_trace_binding"]:
            raise ValueError("Duplicate, inapplicable, or missing source trace")
        seen.add(key)
        b,f=row["base"],row["corrected_factor"]
        if not all(type(v) in (int,float) and math.isfinite(v) for v in (b,f)) or not .75<=f<=1.25 or f!=round(f,3):
            raise ValueError("Invalid base or registered rounded/clipped factor")
        for name,alpha in (("alpha_1",1),("alpha_0_5",.5),("alpha_0",0)):
            factor=round(min(1.25,max(.75,1+alpha*(f-1))),3)
            expected={"factor":factor,"forecast":round(b*factor,2)}
            if row["views"][name]!=expected:
                raise ValueError("Mismatch in "+name)
        if row["views"]["alpha_1"]["forecast"]!=row["corrected_control_point"]:
            raise ValueError("Alpha one fails corrected-control reproduction")
        source=row["base_source"]
        if source=="provider":
            raw=row["raw_provider"]
            if type(raw) not in (int,float) or not math.isfinite(raw) or round(raw,2)!=b:
                raise ValueError("Provider projection and rounded base differ")
        elif source!="fallback" or row["raw_provider"] is not None:
            raise ValueError("Invalid provider/fallback partition")
        counts[source]+=1
        counts["eligible"]+=1
    if not seen:
        raise ValueError("No actual rows supplied")
    return counts


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("owner_trace",type=Path)
    a=p.parse_args()
    print(json.dumps(check(json.loads(a.owner_trace.read_bytes())["rows"])))
