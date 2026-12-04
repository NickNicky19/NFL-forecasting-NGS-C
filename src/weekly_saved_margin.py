"""Project the original website margin function onto C's retained two-category cases."""
import argparse
import ast
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace

from contracts_v2 import grade
from shared_game_sim01_metrics import _numeric, _pair
from shared_game_sim01_over_view import load_rows, matched, settlement

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/abc-championship/weekly-forecast-20261201"
PREVIOUS = ROOT / "reports/shared-game-sim-01"
PRODUCTS = ("rec", "pass_td")
SIDES = ("OVER", "UNDER")


def sha(body):
    return hashlib.sha256(body).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def admitted_function(directory):
    contract = read(directory / "web-policy.json")
    source = (directory / "web-build.py").read_bytes()
    if sha(source) != contract["source_bindings"]["pull/build.py"]["sha256"]:
        raise ValueError("Unexpected website source revision")
    func, = [node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == "apply_book"]
    policy = contract["ranking_policy"]["categories"]
    env = {"scoring": SimpleNamespace(CATEGORIES=policy)}
    exec(compile(ast.Module([func], type_ignores=[]), "website:pull/build.py::apply_book", "exec"), env)
    return env["apply_book"]


def margin_side(apply, category, point, line, venue):
    if venue not in ("dk", "sleeper") or point is None or not math.isfinite(point):
        return None
    # The actual function needs historical values only for its independent Over-count field.
    prop = {"key": category, "adj": point, "line": line, "values": []}
    dk = {category: {"open": line, "close": line}} if venue == "dk" else {}
    sleeper = {category: {"line": line}} if venue == "sleeper" else {}
    lean = apply([prop], dk, sleeper)[0]["lean"]
    return lean.upper() if lean else "ABSTAIN"


def project(source, benchmark, apply, literal=False):
    row = dict(source)
    row["available"] = source["available"] and source["point"] is not None and source["venue"] in ("dk", "sleeper")
    if literal:
        stored = benchmark["saved_margin_side"]
        side = stored.upper() if stored else "ABSTAIN"
    else:
        side = margin_side(apply, row["category"], row["point"], row["line"], row["venue"])
    row["selected_side"] = side if row["available"] else None
    row["status"] = grade(row["actual"], row["line"], row["selected_side"], row["appearance"] if row["actual"] is not None else "MISSING_ACTUAL") if row["available"] else "UNAVAILABLE_FORECAST"
    row["archived_fallback"] = False
    return row


def side_lists(rows, side, mask):
    batches = defaultdict(list)
    for row in rows:
        batch = batches[row["game_origin_key"]]
        if row["available"] and row["selected_side"] == side and (mask is None or row["case_id"] in mask):
            batch.append(row)
    return {k: sorted(v, key=lambda r: (-abs(r["point"]-r["line"]), r["case_id"])) for k,v in batches.items()}


def mask_hash(rows):
    ids = sorted(row["case_id"] for row in rows)
    return sha(json.dumps(ids, separators=(",", ":")).encode())


def summary(rows):
    picks = [r for r in rows if r["selected_side"] in SIDES]
    values = settlement(picks)
    values.update(eligible=len(rows), available=sum(r["available"] for r in rows),
                  unavailable=sum(not r["available"] for r in rows),
                  abstained=sum(r["available"] and r["selected_side"] not in SIDES for r in rows),
                  eligible_unknown=sum(r["actual"] is None for r in rows),
                  distinct_games=len({r["game_id"] for r in rows}), selected_games=len({r["game_id"] for r in picks}),
                  distinct_selected_player_games=len({r["player_game_key"] for r in picks}),
                  coverage=len(picks)/len(rows) if rows else None,
                  restored_website_fallback=sum(r["archived_fallback"] for r in picks),
                  declared_native=sum(r["native"] is True for r in picks),
                  declared_fallback=sum(r["fallback"] is True for r in picks),
                  selected_unattributed=sum(r["native"] is not True and r["fallback"] is not True for r in picks),
                  selected_mask_sha256=mask_hash(picks), numerical=_numeric([r for r in rows if r["available"]]))
    for side in SIDES:
        selected = [r for r in picks if r["selected_side"] == side]
        values[side] = dict(**settlement(selected), mask_sha256=mask_hash(selected))
    return values


def execute(private, output):
    apply = admitted_function(private)
    spec = read(PREVIOUS / "execution-v1/INPUT_REBUILD_RECEIPT.json")
    binding, = [b for b in spec["private_views_reopened"] if b["relative_private_role"].endswith("benchmarks.jsonl")]
    body = (ROOT / "private/shared-game-sim-01" / binding["relative_private_role"]).read_bytes()
    if len(body) != binding["bytes"] or sha(body) != binding["SHA256"]:
        raise ValueError("Original saved lean binding")
    benchmarks = {r["case_id"]: r for r in map(json.loads, body.splitlines())}
    groups = load_rows()
    b_rows = read(PREVIOUS / "execution-v1/intake/B_FROZEN_CANDIDATE_ROSTER_V3.json")["candidates"]
    b_point = {"B::"+r["candidate_id"]+"::PRIMARY" for r in b_rows if r["frozen_decision_policy"].endswith("STRICT_POINT_VS_LINE")}
    records, comparisons, gaps, witness = [], [], [], {}
    for category in PRODUCTS:
        refs = {m:{cid:project(r, benchmarks[cid], apply, literal=m=="W0") for cid,r in groups[category,m].items()}
                for m in ("W0","W1")}
        for (cat,method), saved in sorted(groups.items()):
            if cat != category:
                continue
            if method in refs:
                system = refs[method]
            elif method in b_point or method.endswith(("::MEAN_POINT","::MEDIAN_POINT")):
                system = {cid:project(r, benchmarks[cid], apply) for cid,r in saved.items()}
            else:
                gaps.append(dict(category=category,method=method,reason="No registered point-margin mapping; original law, constant-side or unavailable product retains its own record."))
                continue
            native_count = sum(r["available"] for r in system.values())
            modes = ["ARCHIVED_CONTROL"] if method in refs else ["NATIVE_AVAILABLE"]
            if method not in refs and native_count:
                modes.append("WITH_ARCHIVED_W0_FALLBACK")
            for mode in modes:
                full = {cid:(dict(refs["W0"][cid], native=False, fallback=True, archived_fallback=True)
                             if not r["available"] and mode=="WITH_ARCHIVED_W0_FALLBACK" else r)
                        for cid,r in system.items()}
                for week in ["ALL",4,5,6,7,8,9]:
                    rows=[r for r in full.values() if week=="ALL" or r["week"]==week]
                    key=dict(category=category,method=method,system=mode,week=week)
                    record=dict(**key,**summary(rows))
                    records.append(record)
                    for name, reference in refs.items():
                        if name==method:
                            continue
                        baseline=[reference[r["case_id"]] for r in rows]
                        common={r["case_id"] for r,b in zip(rows,baseline) if r["available"] and b["available"]}
                        for side in SIDES:
                            selected=side_lists(rows, side, None)
                            picks=[r for batch in selected.values() for r in batch]
                            same=[reference[r["case_id"]] for r in picks]
                            identical=_pair(picks,same)
                            identical.update(baseline_abstained=sum(r["available"] and r["selected_side"] not in SIDES for r in same),
                                             baseline_unavailable=sum(not r["available"] for r in same),
                                             selected_unknown=sum(r["actual"] is None for r in picks))
                            own=matched(selected,side_lists(baseline,side,None))
                            common_lists=matched(side_lists(rows,side,common), side_lists(baseline,side,common))
                            comparisons.append(dict(**key,side=side,baseline=name,same_cases=identical,own_full=own,
                                                    common_available=len(common),own_common=common_lists))
                            if week!="ALL":
                                witness[(category,method,mode,str(week),side)]=[r["case_id"] for r in picks]
    owner_witness={"|".join(key):values for key,values in witness.items()}
    evidence=gzip.compress(json.dumps(owner_witness,sort_keys=True,separators=(",",":")).encode(),mtime=0)
    (private / "saved_margin_memberships.json.gz").write_bytes(evidence)
    result=dict(version="C-RETAINED-ORDINARY-MARGIN-v1",freeze="7e70995646a3e28a32262d025b89e4ec96971ce3",
                records=records,paired=comparisons,unmapped=gaps,private_membership=dict(bytes=len(evidence),sha256=sha(evidence)),
                full_selector="SOURCE_BLOCKED: retained final archives lack authenticated ordered batches, complete player/gate fields, as-of history and arm-specific earlier frozen slots.")
    raw=json.dumps(result,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
    target=output/"SAVED_MARGIN_RESULTS.json.gz"
    target.write_bytes(gzip.compress(raw,mtime=0))
    if json.loads(gzip.decompress(target.read_bytes()))!=result:
        raise ValueError("Result readback failed")
    with (output/"SAVED_MARGIN_WEEKLY.csv").open("w") as f:
        fields=["category","method","system","week","eligible","available","unavailable","abstained","selected","decided","wins","losses","unknown","pushes","voids","restored_website_fallback","selected_mask_sha256"]
        writer=csv.DictWriter(f,fields+["over_wins","over_losses","under_wins","under_losses"],lineterminator="\n")
        writer.writeheader()
        for r in records:
            writer.writerow(dict({k:r[k] for k in fields},over_wins=r["OVER"]["wins"],over_losses=r["OVER"]["losses"],under_wins=r["UNDER"]["wins"],under_losses=r["UNDER"]["losses"]))
    return len(records),len(comparisons)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=REPORT)
    args=parser.parse_args()
    print(execute(args.private,args.output))
