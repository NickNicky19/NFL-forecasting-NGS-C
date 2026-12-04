"""Prepare owner-local inputs for the requested row/list review of frozen Over views."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
from shared_game_sim01_over_view import load_rows, select, POLICIES, OUT


def main(output, receipt):
    results = json.loads(gzip.decompress((OUT/"COMPARISON.json.gz").read_bytes()))
    rows = load_rows()
    full = {(p["category"], p["method"], p["policy"], p["capacity"]):p
            for p in results["policies"] if p["week"] == "ALL"}
    fields = ("method category case_id canonical_case_key season week game_id player_id venue line "
              "position outcome_version actual available selected_side status game_origin_key native fallback "
              "point probabilities ranking_score eligibility line_classification").split()
    subset = [(cat,m) for cat,m in rows if m in {"W0","W1"} or m.startswith(("B::","C-","C::"))]
    raw = [{k:r[k] for k in fields if k in r} for k in subset for r in rows[k].values()]
    packages = []
    for family in ("OVER_THEN_CAP","EXISTING_CAP_THEN_OVER"):
        lists = []
        for cat, method in subset:
            for name, cap in POLICIES:
                if name not in ("OVER_ALL",family):
                    continue
                result = full[cat,method,name,cap]
                ranked = select(list(rows[cat,method].values()),name,cap)
                ids = [r["case_id"] for group in ranked.values() for r in group]
                if len(ids) != result["selected"] or len(set(ids)) != len(ids):
                    raise ValueError("Committed list counts differ")
                over = {k:result[k] for k in ("selected","wins","losses","decided")}
                lists.append(dict(category=cat,method=method,policy=name,fraction=cap,case_ids=ids,
                                  own_selected_summary=dict(OVER=over,UNDER=dict.fromkeys(over,0),COMBINED=over)))
        data = json.dumps(dict(scope=family+"; prior filter/labels preserved; memberships deterministically reopened from committed raw grades and frozen ranking",raw_grades=raw,own_selection_policies=lists),
                          sort_keys=True,separators=(",",":")).encode()
        gz = gzip.compress(data,mtime=0)
        if len(data) > 32*2**20 or len(gz) > 8*2**20:
            raise ValueError("Witness exceeds independent reader cap")
        path = output/(family+".json.gz")
        if path.exists() and path.read_bytes()!=gz:
            raise ValueError("Refusing to replace a different witness")
        path.write_bytes(gz)
        packages.append(dict(policy=family,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                             bytes=len(gz),decoded=len(data),raw_procedure_rows=len(raw),lists=len(lists)))
    receipt.write_text(json.dumps(dict(state="PREPARED_PRIVATE_BODIES;B_ROW_CHECK_PENDING",packages=packages,
        scope="Prior strict-crossing views; A's protected memberships belong to A. Shared W0/W1 and overlapping cases remain dependent. Includes both Over list orders separately. Prior numerical and threshold rankings intact; two files must not be summed as new cases. No external row transfer or new test of prediction skill.",
        verifier="B/.../tools/verify_over_policy_artifacts_b_v1.py @ ac4d1447834b3510f0a7df81756c97684be81275",
        review="One registered B stage with read-only data-local invocation by C if private access requires it. B independently checks allowed output and states scope."),indent=2)+"\n")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output",type=Path)
    ap.add_argument("receipt",type=Path)
    args=ap.parse_args()
    main(args.output,args.receipt)
