"""Grade retained original website archives with their registered statistical grader."""
import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import statistics
from types import ModuleType

from weekly_history_evidence import PINS, digest
from shared_game_sim01_metrics import _numeric


SNAPSHOTS = (
    ("9e15a823bc0731027d8b9bd68d6c652c105c74f4", 45509968908, "2026-11-24T23:28:22Z"),
    ("6815eaa3e3b57eacc4833f43a5710c7bc09d49a5", 45718019312, "2026-11-25T23:03:00Z"),
)
GRADER_SHA = "59b1c6b0044c8571f5695b178ede5469b34e6db77c46a75eb98b7780cd184d1e"
LABEL_SHA = "7045a8ced4e918414d55bdeba1f79b18b120ae153c226640da8c1fdd90b58b33"


def grader(directory):
    path = directory / "web-scoring.py"
    if digest(path) != PINS["web-scoring.py"] or digest(directory/"web-grade.py") != GRADER_SHA:
        raise ValueError("Unexpected source/grade version")
    scoring = ModuleType("scoring")
    exec(compile(path.read_bytes(), "pinned:scoring", "exec"), scoring.__dict__)
    selected = {"_number", "played", "participation", "result", "tally", "_bound_stats", "_prop_result", "grade_week"}
    nodes = [n for n in ast.parse((directory/"web-grade.py").read_bytes()).body
             if isinstance(n, ast.FunctionDef) and n.name in selected]
    version = "statistical-presence-verified-int-v7-20261112"
    env = dict(scoring=scoring, Counter=Counter, math=math, statistics=statistics,
               GRADING_VERSION=version, RESULTS=("hit","miss","push","dnp","unresolved"))
    if len(nodes) != len(selected):
        raise ValueError("Incomplete grader")
    exec(compile(ast.Module(nodes, type_ignores=[]), "pinned:grade", "exec"), env)
    return env


def score(directory):
    read = lambda name: json.loads((directory/name).read_bytes())
    if digest(directory/"cache-w12.json") != LABEL_SHA or digest(directory/"web-board.json") != PINS["web-board.json"]:
        raise ValueError("Unbound final status or player outcome source")
    grades = grader(directory)
    labels = read("cache-w12.json")
    finals = {g["id"] for g in read("web-board.json")["games"] if g["completed"]}
    proofs = read("w12-push-proofs.json")
    out = []
    for rev, run, server_by in SNAPSHOTS:
        name = "web-w12-"+rev[:8]+".json"
        arc = read(name)
        pushes = proofs[str(run)]["push_or_build_lines"]
        if not any(rev[:7] in l and "HEAD -> main" in l for l in pushes):
            raise ValueError("No matching server push receipt")
        if server_by >= min(g["kickoff"] for g in arc["games"]):
            raise ValueError("Pre-slate persistence not established")
        official = grades["grade_week"](arc, labels, finals)
        for side in ("top_over","top_under"):
            official[side].pop("picks")
        panels = defaultdict(lambda: {"issued":0,"graded":0,"unknown":0,"native_provider":0,"fallback":0,
                                     "sum_abs_error":0.0,"sum_signed_error":0.0})
        by_source=defaultdict(list)
        balance = Counter()
        for player in arc["players"]:
            if player["late"]:
                balance["late_players"] += 1
                continue
            row = grades["_bound_stats"](arc, player, labels.get(player["id"]))
            accepted = grades["participation"](row) == "played" and player["game_id"] in finals
            for prop in player["props"]:
                balance["prop_records"] += 1
                value = prop.get("adj")
                if value is None or not math.isfinite(value):
                    continue
                p = panels[prop["key"]]
                p["issued"] += 1
                p["native_provider" if prop["source"] == "model" else "fallback"] += 1
                y = grades["scoring"].stat_value(prop["key"],row["stats"]) if accepted else None
                stratum="PROVIDER_BASE" if prop["source"]=="model" else "HISTORY_FALLBACK_BASE"
                by_source[prop["key"],stratum].append(dict(point=value,actual=y,available=True))
                if y is None:
                    p["unknown"] += 1
                    continue
                p["graded"] += 1
                p["sum_abs_error"] += abs(value-y)
                p["sum_signed_error"] += value-y
        for p in panels.values():
            p["MAE"] = p["sum_abs_error"]/p["graded"] if p["graded"] else None
            p["bias"] = p["sum_signed_error"]/p["graded"] if p["graded"] else None
        out.append(dict(commit=rev, archive_sha256=digest(directory/name), saved_UTC=arc["saved_at"],
                        proof_run=run, server_persistence_upper_bound_UTC=server_by, games=len(arc["games"]),
                        final_games=len(finals & {g["id"] for g in arc["games"]}), players=len(arc["players"]),
                        counts=dict(balance), issued_numeric=sum(p["issued"] for p in panels.values()),
                        native_numerical=panels, numerical_by_source={f"{k}/{s}":dict(issued=len(v),ungradeable=sum(t["actual"] is None for t in v),scores=_numeric(v)) for (k,s),v in by_source.items()}, owner_grader_on_this_snapshot=official))
    return {"season":2026,"week":12,"website_original_snapshots":out,"primary_descriptive_snapshot":SNAPSHOTS[-1][0],
            "scope":"Two distinct pre-slate native refreshes, latest pre-slate shown separately; never sum snapshots. Quote observation unavailable. Unknown outcome and participation preserved. Archived site fpts and anytime fields do not certify the inherited exact PPR or a complete binary market. This archive calculation covers two signed lists of up to 12 legs. The separate November 25 hosted first-six original and its grades are bound in the owner-binding-v2 original evidence.",
            "labels":{"source_commit":"ab10cbe2dd3e1d3dbd20fb6d54e45902a1e5cd6f","source_sha256":LABEL_SHA,"grader_sha256":GRADER_SHA},
            "A_B_C":"MISSING_WEEK12_FORECAST_EVIDENCE","four_owner_overall":"NOT_ESTABLISHED",
            "search":"Examined A/B/C discovery, prospective packet paths, research branch trees and alternate branch heads. A 99 heads, B 2, C 62. Earlier-season W12 fits, reconstructed designs and the closed zero-forecast DEN–PIT do not qualify. Private unsubmitted originals are outside this scope."}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.write_text(json.dumps(score(a.inputs),indent=2)+"\n")
