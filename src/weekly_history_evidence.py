"""C's read-only fixed-cohort check. No production feature writer or grader."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys
from types import ModuleType



ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "int-index.json": "89d755d633f6d3e939b997c2ee7cf638c56be8f3f2ad263e0506d3fce58c1164",
    "web-matchup.py": "eaf627730041060ad16dd9930accfe54a54cf5fb49bb42d18680b5c572ddd7a5",
    "web-scoring.py": "90a9d201581b20c4e757912ce7dbf4941a6a90784d721c80367341511c652a2d",
    "web-board.json": "ce6a68ea71c61326fd4fdecdc0bd35546021719f5a93a13548c0e525ee5490fe",
}
BOOK = "b0fe332b765cd0ef72887e06f36debef76829089e4f3ceb563f0ed85d93d0762"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(team):
    return {"JAC": "JAX", "LA": "LAR", "WSH": "WAS"}.get(team, team)


def same(x, y):
    return x == y if x is None or y is None else abs(x - y) < 1e-10


def main(inputs, book, identity, facts):
    for name, expected in PINS.items():
        if digest(inputs / name) != expected:
            raise ValueError(f"Immutable source mismatch: {name}")
    if digest(book) != BOOK:
        raise ValueError("Wrong workbook")
    receipts = json.loads((inputs / "cached-input-receipts.json").read_bytes())
    for item in receipts:
        if item["local_name"].startswith("cache-w") and digest(inputs / item["local_name"]) != item["sha256"]:
            raise ValueError("Weekly cache binding failed")
    # These two reviewed, hash-pinned pure source modules contain the production statistic and factor.
    for name in ("scoring", "matchup"):
        module = ModuleType(name)
        exec(compile((inputs / f"web-{name}.py").read_bytes(), name, "exec"), module.__dict__)
        sys.modules[name] = module
    scoring, matchup = sys.modules["scoring"], sys.modules["matchup"]
    board = json.loads((inputs / "web-board.json").read_bytes())
    positions = {p["id"]: p["pos"] for p in board["players"]}
    weeks = {i: json.loads((inputs / f"cache-w{i:02}.json").read_bytes()) for i in range(1, 12)}
    changed = {w: dict(rows) for w, rows in weeks.items()}
    index = json.loads((inputs / "int-index.json").read_bytes())
    cutoff = datetime.fromisoformat(board["generated_at"].replace("Z", "+00:00"))
    counts, obs, keys = Counter(), [], set()
    comparison = Counter()
    bridges = {(str(r["source_game_id"]), str(r["source_player_id"])): r
               for r in json.loads(identity.read_bytes()) if r["category"] == "pass_int"
               and r["status"] == "READY_RECONSTRUCTED_IDENTITY_USAGE_TEAM"}
    with gzip.open(facts, "rt") as f:
        native = {(r["game_id"], r["player_id"]): r for r in csv.DictReader(f)}
    for case in index["cases"]:
        w, pid, event = case["week"], str(case["player_id"]), str(case["game_id"])
        src, v = case["source"], case["verified_value"]
        source_body = index["game_sources"][event]
        identity_proof = case["identity_admission"]
        bridge_id = identity_proof.get("bridge", {}).get("espn_id")
        if identity_proof.get("equal_birth_date") is True:
            bridge_id = identity_proof["espn_athlete_id"]
        if ((w, pid) in keys or src["event_id"] != event or src["column"] != "INT"
                or src["passing_group"] != "passing" or src["final_status"] not in {"Final", "Final/OT"}
                or src["season"] != 2026 or src["week"] != w or src["reported_text"] != str(int(v))
                or v < 0 or int(v) != v or src["raw_SHA256"] != source_body["raw_SHA256"]
                or src["observed_at_UTC"] != source_body["observed_at_UTC"] or case["position"] != "QB"
                or bridge_id != src["espn_athlete_id"]):
            raise ValueError("Final statistical observation/identity conflict")
        keys.add((w, pid))
        obs.append(src["observed_at_UTC"])
        if datetime.fromisoformat(obs[-1]) > cutoff:
            raise ValueError("Observation after diagnostic cutoff")
        e = weeks[w].get(pid)
        if not e or not matchup.played(e) or norm(e["opp"]) != norm(case["opponent"]) or norm(e["team"]) != norm(case["team"]):
            counts["excluded_participation_or_event"] += 1
        else:
            value = scoring.stat_value("pass_int", e["stats"])
            if value is None and "pass_int" not in e["stats"]:
                changed[w][pid] = {**e, "stats": {**e["stats"], "pass_int": v}}
                counts["supplemented"] += 1
            elif value == v:
                counts["already_native"] += 1
            else:
                counts["conflict"] += 1
        bridge = bridges.get((event, pid))
        row = native.get((bridge["canonical_game_id"], bridge["canonical_player_id"])) if bridge else None
        if not row or row["passing_interceptions"] == "" or row["position"] != "QB":
            comparison["no_qualified_C_binding"] += 1
        elif norm(row["team"]) != norm(case["team"]) or norm(row["opponent_team"]) != norm(case["opponent"]):
            comparison["event_team_conflict"] += 1
        elif float(row["passing_interceptions"]) != v:
            comparison["value_conflict"] += 1
        else:
            comparison["C_explicit_zero" if v == 0 else "C_explicit_positive"] += 1
    pop = Counter()
    for w, rows in weeks.items():
        for pid, e in rows.items():
            if positions.get(pid) != "QB" or not e.get("opp") or not matchup.played(e):
                pop["outside_fixed_board_QB_opponent_appearance"] += 1
                continue
            pop["eligible"] += 1
            if scoring.stat_value("pass_int", e["stats"]) is not None:
                pop["native_known"] += 1
            elif scoring.stat_value("pass_int", changed[w][pid]["stats"]) is not None:
                pop["supplemented_known"] += 1
            else:
                pop["unknown"] += 1
    mx = [matchup.Matchups(data, positions) for data in (weeks, changed)]
    from openpyxl import load_workbook
    sheets = load_workbook(book, read_only=True, data_only=True)
    targets = {(r[1], r[0]): r for r in sheets["All prop factors"].values if r[3] == "Interceptions"}
    result = Counter()
    mismatch = Counter()
    for r in list(sheets["Verified INT zeros"].values)[9:]:
        if (r[0], r[1]) not in targets:
            continue
        fact = targets[r[0], r[1]]
        pid, source = str(fact[5]), fact[7]
        expected_change = r[9] != r[10]
        result["stored_changed" if expected_change else "stored_unchanged"] += 1
        findings = []
        for j in (0, 1):
            entries = mx[j].games[pid]
            values = [v for _, stats in entries if (v := scoring.stat_value("pass_int", stats)) is not None]
            avg = statistics.mean(values) if values else None
            f, n = mx[j].factor(r[1], "QB", "pass_int", avg)
            findings.append((f, n))
            if len(values) != r[3+j] or not same(avg, r[7+j]):
                mismatch["target_history_before" if not j else "target_history_after"] += 1
            if not same(f, r[9+j]) or n != r[12+j]:
                mismatch["factor_or_sample_before" if not j else "factor_or_sample_after"] += 1
        result[source+"_rows"] += 1
        if findings[0][0] != findings[1][0]:
            result[source+"_changed"] += 1
    return {
        "evidence": "C read-only controlled W12 board-proxy reconstruction; Website implementation and independent B review separate",
        "pins": PINS, "workbook_sha256": BOOK, "cache_pins": [dict(path=x["path"],sha256=x["sha256"])
            for x in receipts if x["local_name"].startswith("cache-w")],
        "scope": {"verified_cases":len(keys), "verified_zeros":sum(c["verified_value"]==0 for c in index["cases"]),
            "games":len(index["game_sources"]), "by_week":dict(sorted(Counter(c["week"] for c in index["cases"]).items())),
            "observed_UTC_range":[min(obs),max(obs)],"index_created_UTC":index["created_at_UTC"],"diagnostic_board_UTC":board["generated_at"]},
        "index_integrity_scope": "Validated pinned index/metadata, final INT cell identity, declared source hashes and clocks. Native ESPN bodies not re-fetched. Only the published selected 88 have this proof.",
        "overlay":dict(counts), "fixed_2026_W1_W11_board_proxy_population":dict(pop),
        "factors":dict(result),"workbook_replay_discrepancies":dict(mismatch),
        "C_native_W4_W9_applicability":{"counts":dict(comparison),"facts_sha256":digest(facts),"identity_sha256":digest(identity),
            "limit":"C's earlier public football fact table and retained prior-team identities. Absent bindings stay unknown. M3-0 rec E0_OP does not consume pass_int. No fit or forecast changed."},
        "limitations":"Fixed published W12 board positions applied to both arms. Calendar-historical effective membership and all league player-games remain unproved. Valid only for the retrospective zero-only sensitivity, without a predictive score. No change to published picks, historical grading or production source admission."
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "book", "identity", "facts", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    data = main(args.inputs, args.book, args.identity, args.facts)
    args.output.write_text(json.dumps(data, indent=2)+"\n")
