"""Produce C's advance obligation view, or classify an original with its owner-verified receipt."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import re
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT/"reports/abc-championship/weekly-forecast-20261201"
SIM = ROOT/"reports/shared-game-sim-01"
REGISTRY = "COMMON-ASOF-T30-ISSUE-T15-v1"
PRODUCT = "C-M3-v1.1::rec::M3-0::base::MEAN_POINT"
CHICAGO = ZoneInfo("America/Chicago")
NY = ZoneInfo("America/New_York")
OWNERS = {"A":"NFL-forecasting","B":"NFL-forecasting-V2","C":"NFL-forecasting-NGS-C","Website":"nicks-expert-nfl-picks"}
STATES = {"UNSUPPORTED","MISSING_SOURCE","STALE_INPUT","UNAVAILABLE_MODEL","INSUFFICIENT_AUTHORITY",
          "FAILED_EXECUTION","MISSED_DEADLINE","DELIVERY_FAILURE"}
BINDINGS = {"source_admission","feature","fitted_model","forecast_recipe","selector","grader"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def utc(value):
    t = datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.utcoffset() is None:
        raise ValueError("Aware timestamp required")
    return t.astimezone(timezone.utc)


def stamp(t):
    return t.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")


def retain(path, data):
    # Advance commitments must survive later refreshes and retries byte-for-byte.
    from m3_reception_producer import write_once
    write_once(path,data)


def write_json(path, obj):
    retain(path,(json.dumps(obj,indent=2,ensure_ascii=False)+"\n").encode())


def schedule(native_schedule):
    with gzip.open(ROOT/"sources/m3-reception-recovery-v1/weekly-origin-schedule.csv.gz","rt") as file:
        registered = {r["game_id"]:r for r in csv.DictReader(file) if r["game_type"]=="REG"}
    games = []
    with native_schedule.open() as src:
        for row in csv.DictReader(src):
            if row["season"]!="2026" or row["game_type"]!="REG" or not 13<=int(row["week"])<=16:
                continue
            if any(row[k]!=registered[row["game_id"]][k] for k in ("gameday","gametime","week","home_team","away_team")) or not row["espn"].isdigit():
                raise ValueError("Unbound scheduled event")
            k=datetime.fromisoformat(row["gameday"]+"T"+row["gametime"]).replace(tzinfo=NY)
            g=dict(season=2026,week=int(row["week"]),game=row["game_id"],native_event=row["espn"],
                   away=row["away_team"],home=row["home_team"],kickoff_UTC=stamp(k),kickoff_Chicago=k.astimezone(CHICAGO).isoformat())
            for name,minutes in (("prepare",60),("cutoff",30),("deadline",15),("maximum_M3_expiry",5)):
                at=k-timedelta(minutes=minutes)
                g[name+"_UTC"]=stamp(at)
                g[name+"_Chicago"]=at.astimezone(CHICAGO).isoformat()
            games.append(g)
    if len({g["game"] for g in games})!=len(games) or len({g["native_event"] for g in games})!=len(games):
        raise ValueError("Duplicate game binding")
    games.sort(key=lambda g:(g["kickoff_UTC"],g["game"]))
    for w in (13,14,15,16):
        subset=[g for g in games if g["week"]==w]
        for index,g in enumerate(subset):
            g["panel"]="PRIMARY_FIRST_GAME" if index==0 else "SECONDARY_PRESPECIFIED_SLATE"
        # At capture the current native schedule and strict prior-game set must still agree.
        k=utc(subset[0]["kickoff_UTC"])
        eligible=lambda t: {key for key,r in registered.items() if r["gametime"] and
            datetime.fromisoformat(r["gameday"]+"T"+r["gametime"]).replace(tzinfo=NY)+timedelta(days=7)<t}
        subset[0]["historical_training_query_sets_compatible_at_prep_cutoff"]=eligible(k)==eligible(k-timedelta(minutes=60))==eligible(k-timedelta(minutes=30))
    return games


def nominees():
    files={"A":SIM/"execution-v1/intake/A_CANDIDATE_HANDOFF_V1.json","B":SIM/"execution-v1/intake/B_FROZEN_CANDIDATE_ROSTER_V3.json",
           "C":SIM/"roster/C_SHORTLIST.json"}
    sources={k:json.loads(v.read_bytes()) for k,v in files.items()}
    cats=sources["C"]["categories"]
    forward=json.loads((ROOT/"protocol/PROSPECTIVE_V4.json").read_bytes())
    entries=[]
    for cat in cats:
        for owner in OWNERS:
            row=dict(category=cat,owner=owner,reviewer="C" if owner=="B" else "B",
                     decision="SHADOW" if owner!="Website" else "KEEP_INCUMBENT")
            if owner=="Website":
                product={"anytime_td":"inherited rush-or-rec event; count/td_chance alone insufficient",
                         "nick-chart-ppr-v1":"exact nick-chart-ppr-v1; site fpts/provider PPR is a different endpoint"}.get(cat,"literal saved adj")
                row.update(procedure="sleeper-matchup-classic-presence-strict-v2",product=product,challengers=[],
                           params="ab10cbe2dd3e1d3dbd20fb6d54e45902a1e5cd6f:pull/build.py + pull/matchup.py + pull/scoring.py",
                           source="stat-keys-presence-strict-v3; provider or qualified seasonal-history fallback",
                           horizon="Actual native publish clock. New T30 cohort requires owner adoption and real source/issue clocks.",
                           next="Website original issued board and proof. Bind versioned corrected successor only when actually released.")
            else:
                src=sources[owner]
                arms=[x for x in src.get("candidates",src.get("entries",[])) if x["category"]==cat]
                arm=arms[0]
                ids=[x.get("procedure_id",x.get("candidate_id",x.get("id"))) for x in arms]
                if owner=="A":
                    prod=arm["selector"]["product"]
                    row.update(params=arm["selector"],source=src["information_contract"]["A_shortlisted_inputs"],roles=arm["role_scope"],
                               next="A binds current protected inputs/model, output and genuine native issue. Count A additionally needs its registered authorized upload connection.")
                elif owner=="B":
                    prod=arm["primary_output"]
                    row.update(params=arm["exact_procedure_id"],source=arm["family_lineage"],history=arm["history"],policy=arm["frozen_decision_policy"],
                               next="B provides current-origin context/model and original owner packet. C checks the permitted rows independently.")
                else:
                    prod="MEAN_POINT" if cat in ("rec","rec_yd") else ("EVENT_PROBABILITY" if cat=="anytime_td" else "LAW_DIRECTION")
                    row.update(params=arm["bindings"],source=arm["information"],roles=arm["role_scope"],history=arm["history"],fallback=arm["fallback"],
                               next="C exact current-origin model, query and actual time-bound source. For a law-grade require a real compatible offer.")
                row.update(procedure=ids[0],product=prod,challengers=ids[1:2] if cat in ("rec","pass_td","pass_cmp") else [],
                           frozen_owner_entry=files[owner].relative_to(ROOT).as_posix()+"#"+ids[0],
                           horizon="Retain owner-native cutoff and training rule; primary comparison requires explicitly covered as-of T30 issuance.")
            if cat=="rec" and owner=="C":
                row.update(exact_delivery_product=PRODUCT,next="Fresh WR/TE seven-day/weekly-boundary design, successor ledger/account, native-status and Website preissue registry/catalog. Mean only.")
            if owner=="C":
                target="fpts" if cat=="nick-chart-ppr-v1" else cat
                forward_id="C-FORWARD-P2-v4/"+target
                original_id=row["procedure"]
                row["historical_comparison_nominee"]=original_id
                row["registered_forward"]={"id":forward_id,"native_arm":forward["primary"]["arms"][target],
                    "policy_id":forward["id"],"history":forward["primary"]["history"],"family":forward["primary"]["family"],
                    "update":forward["update_rule"]["refit"],"role_and_fallback":"protocol/PROSPECTIVE_V4.json; src/prospective_v4.py",
                    "code_sha256":sha((ROOT/"src/prospective_v4.py").read_bytes())}
                if cat!="rec":
                    row.update(procedure=forward_id,product=("EVENT_PROBABILITY" if cat=="anytime_td" else "MEAN_POINT"),
                               params=row["registered_forward"],source=forward["source_policy"],history=forward["primary"]["history"],
                               fallback="Safe-model restored role/global prior with declared weight; retain per-row attribution.",
                               challengers=[],frozen_owner_entry="protocol/PROSPECTIVE_V4.json#primary")
                    row["separate_outputs"]=["mean","median/event","exact compatible probability if qualified","independently typed selection"]
                else:
                    row["challengers"]=[forward_id]
            if cat=="anytime_td":
                row["special_gate"]="Known positive rushing/receiving TD can resolve YES. A NO requires complete compatible components. Never invent an opposite offered side."
            if cat=="nick-chart-ppr-v1":
                row["special_gate"]="Exact inherited component weights and completeness; label independently available provider total separately. Real matching offers required for directions."
            entries.append(row)
    return dict(freeze="Original shortlists in original order; coordinator's finite reporting nominees. Feasibility and owner uptake are separate. No weekly reselection. Closed/research-only alternatives stay in their original records.",
                source_SHA256={k:sha(v.read_bytes()) for k,v in files.items()},entries=entries)


def obligations(games, registry):
    for game in games:
        for r in registry["entries"]:
            for procedure in [r["procedure"],*r["challengers"]]:
                primary = procedure==r["procedure"]
                yield dict(week=game["week"],game=game["game"],native_event=game["native_event"],panel=game["panel"],
                           cutoff_UTC=game["cutoff_UTC"],deadline_UTC=game["deadline_UTC"],owner=r["owner"],category=r["category"],
                           procedure=procedure,functional=r["product"] if primary else "OWN_FROZEN_PRODUCT_IN_SHORTLIST",
                           role="PRIMARY_NOMINEE" if primary else "NAMED_CONDITIONAL_CHALLENGER",
                           calendar_state="EXPECTED_BEFORE_DEADLINE",issued=0,graded=0,
                           player_universe="Await owner source-bound eligible IDs before outcome; unavailable count is unknown until roster/source binding.",
                           readiness=("Exact component/offer contract required" if r.get("special_gate") else
                           "Owner native baseline runner observed; exact common capture pending" if r["owner"]=="Website" else
                           "Owner account and current-origin model/source required"))


def timing(issue, server, latest_source, game, policy):
    issue, server, latest = map(utc, (issue, server, latest_source))
    if latest > issue or server < issue:
        raise ValueError("Future source or broken persistence chronology")
    if server >= utc(game["kickoff_UTC"]):
        return "MISSED_DEADLINE"
    if policy != REGISTRY:
        return "NATIVE_ONLY"
    if latest > utc(game["cutoff_UTC"]) or server > utc(game["deadline_UTC"]):
        return "LATE_ORIGIN_SHADOW"
    return "PRIMARY_MATCHED_ELIGIBLE"


def m3_origin_state(game, binding, run, proof, last_feature):
    issued = utc(run["issued_UTC"])
    native = utc(run["native_source"]["observed_UTC"])
    expiry = utc(run["actual_expiry_UTC"])
    if expiry <= issued or expiry > utc(game["maximum_M3_expiry_UTC"]) or expiry > native+timedelta(minutes=30):
        raise ValueError("Invalid original producer expiry")
    state = timing(run["issued_UTC"],proof["completed_UTC"],max(last_feature,run["native_source"]["observed_UTC"],key=utc),
                   game,binding.get("common_origin_policy"))
    if state == "PRIMARY_MATCHED_ELIGIBLE":
        if native <= utc(game["cutoff_UTC"])-timedelta(minutes=5):
            return "NATIVE_ONLY"
        if utc(proof["completed_UTC"]) >= expiry:
            return "DELIVERY_FAILURE"
    return state


def record_unissued(owner, game, category, procedure, status, reason, evidence, receipt_dir):
    """Append a coordinator receipt backed by an already retained C or admitted peer disposition."""
    from m3_reception_producer import git_body
    with gzip.open(REPORT/"EXPECTED.csv.gz","rt") as file:
        rows = [r for r in csv.DictReader(file) if
                (r["owner"], r["game"], r["category"], r["procedure"]) == (owner, game, category, procedure)]
    if len(rows)!=1 or status not in STATES or not reason.strip():
        raise ValueError("Unknown slot, disposition or missing reason")
    if status=="MISSED_DEADLINE" and datetime.now(timezone.utc)<=utc(rows[0]["deadline_UTC"]):
        raise ValueError("Deadline has not passed")
    revision, path, expected_hash = evidence
    if not re.fullmatch("[a-f0-9]{40}",revision) or not path.startswith(("reports/","prospective/receipts/")):
        raise ValueError("Use an immutable existing owner receipt admitted into C")
    if sha(git_body(revision,path))!=expected_hash:
        raise ValueError("Evidence digest differs")
    slot={"owner":owner,"game":game,"category":category,"procedure":procedure}
    key=sha(json.dumps(slot,sort_keys=True).encode())
    # The failure pertains only to this declared origin. Native and late originals retain their own records.
    receipt=dict(slot=slot,status=status,reason=reason,recorded_by="C coordinator; original evidence retained",
                 deadline_UTC=rows[0]["deadline_UTC"],issued_at_common_origin=0,
                 selected=None,graded=0,owned_evidence={"revision":revision,"path":path,"sha256":expected_hash})
    receipt_dir.mkdir(exist_ok=True,parents=True)
    write_json(receipt_dir/(key+".json"),receipt)
    return receipt


def m3_intake(proof_revision, run_id, server_wire):
    """Reopen actual native originals, the real preissue registration and independent GitHub evidence."""
    import lzma
    from m3_reception_producer import git_body
    if not re.fullmatch(r"C-[A-Za-z0-9-]+",run_id):
        raise ValueError("Invalid run")
    proof=json.loads(git_body(proof_revision,f"prospective/receipts/{run_id}-server.json"))
    commit=proof["capture_commit"]
    root=f"prospective/runs/{run_id}/"
    run=json.loads(git_body(commit,root+"RUN.json"))
    game=next(g for g in json.loads((REPORT/"ORIGINS.json").read_bytes()) if g["game"]==run["event"]["game_id"])
    if run["run"]!=run_id or proof["run"]!=run_id or run["product"]!=PRODUCT or str(run["event"]["native_event_id"])!=game["native_event"]:
        raise ValueError("Unknown game or product")
    def reopened(binding, expected_name):
        if binding["path"]!=root+expected_name:
            raise ValueError("Wrong original object")
        body=git_body(commit,binding["path"])
        if sha(body)!=binding["SHA256"] or len(body)!=binding["bytes"]:
            raise ValueError("Capture byte commitment differs")
        return body
    raw=reopened(run["originals"],"FORECASTS.json.xz")
    manifest=json.loads(reopened(run["inputs"],"INPUT_MANIFEST.json"))
    if sha(raw)!=proof["original_SHA256"] or len(raw)!=proof["original_bytes"]:
        raise ValueError("Different forecast readback")
    meta=json.loads(server_wire)
    url=f"https://github.com/NickNicky19/NFL-forecasting-NGS-C/actions/runs/{proof['workflow_run_id']}"
    if (meta["repository"]["full_name"]!="NickNicky19/NFL-forecasting-NGS-C" or meta["event"]!="pull_request"
            or meta["path"].split("@")[0]!=".github/workflows/c-checks-pages.yml"
            or meta["html_url"]!=url or proof["workflow_run_url"]!=url or meta["status"]!="completed"
            or meta["conclusion"]!="success" or meta["updated_at"]!=proof["completed_UTC"]):
        raise ValueError("Owner workflow proof mismatch")
    prs=meta.get("pull_requests",[])
    if not (any(r["number"]==65 and r["head"]["sha"]==commit for r in prs) or not prs and meta["head_sha"]==commit):
        raise ValueError("Another workflow revision")
    # Read the immutable pre-existing opt-in at the capture revision; a score-time argument cannot grant it.
    index=json.loads(git_body(commit,"reports/abc-championship/EXPORT_INDEX.json"))
    pointer=index["focused_over_policy_v1"]["active_producer_registration"]
    registration=git_body(pointer["revision"],pointer["path"])
    if sha(registration)!=pointer["sha256"]:
        raise ValueError("Owner registration changed")
    binding=json.loads(registration)
    if binding["cohort"]["run"]!=run_id or binding["product"]!=PRODUCT:
        raise ValueError("Wrong registered account")
    reopened(manifest["model"],"CURRENT_MODEL.json.gz")
    query=json.loads(reopened(manifest["query"],"QUERY_PROJECTION.json"))
    admission=run["registry"]
    if (admission["review"]["model_bytes_sha256"]!=manifest["model"]["SHA256"] or
            admission["review"]["query_sha256"]!=manifest["query"]["SHA256"] or
            max(utc(admission[k]) for k in ("registry_registered_at","catalog_registered_at","verified_UTC")) >
            utc(run["native_source"]["observed_UTC"])):
        raise ValueError("Model/query admission was absent at the late native observation")
    rows=json.loads(lzma.decompress(raw))
    ids=[r["player_id"] for r in rows]
    if (not ids or len(set(ids))!=len(ids) or ids!=[r["player_id"] for r in query["rows"]] or
        any(r["product"]!=PRODUCT or r["game_id"]!=game["game"] or r["issued_UTC"]!=run["issued_UTC"]
            or not math.isfinite(r["expected_mean"]) or r["expected_mean"]<0 for r in rows)):
        raise ValueError("Original values or query population disagree")
    native=sum(r["prior_mixture"]<1 for r in rows)
    prior=sum(r["prior_mixture"]==1 for r in rows)
    if (native!=run["native"] or prior!=run["prior_only"] or native+prior!=len(rows) or
            any(not 0<=r["prior_mixture"]<=1 for r in rows)):
        raise ValueError("Original source attribution disagrees")
    state=m3_origin_state(game,binding,run,proof,manifest["source_record_proposal"]["information_cutoff_utc"])
    return dict(state=state,
                game=game["game"],week=game["week"],owner="C",product=PRODUCT,issued=len(rows),graded=0,
                native=run["native"],prior_only=run["prior_only"],source_coverage=run["coverage"],
                late_native_observed_UTC=run["native_source"]["observed_UTC"],issued_UTC=run["issued_UTC"],
                persisted_by_UTC=proof["completed_UTC"],expiry=run["actual_expiry_UTC"],sha256=sha(raw),revision=commit,
                versions=dict(source_admission=manifest["source_record_proposal"]["source_policy_sha256"],
                              feature=manifest["source_record_proposal"]["feature_binding_sha256"],fitted_model=manifest["model"]["SHA256"],
                              forecast_recipe=manifest["source_record_proposal"]["procedure_version"],selector="FORECAST_ONLY",
                              grader="contracts_v2.py@sha256:"+sha(git_body(commit,"src/contracts_v2.py"))),
                offers=0, direction="FORECAST_ONLY",decision="SHADOW_UNTIL_ACTUAL_WEBSITE_DISPOSITION")



def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest="command",required=True)
    prepare=commands.add_parser("prepare")
    prepare.add_argument("schedule",type=Path)
    check=commands.add_parser("intake-m3")
    check.add_argument("proof_revision")
    check.add_argument("run_id")
    check.add_argument("github_run_body",type=Path)
    close=commands.add_parser("record-unissued")
    close.add_argument("owner",choices=OWNERS)
    close.add_argument("game")
    close.add_argument("category")
    close.add_argument("procedure")
    close.add_argument("status",choices=sorted(STATES))
    close.add_argument("reason")
    close.add_argument("evidence",nargs=3,metavar="REFERENCE",help="Immutable C revision, receipt path and SHA256")
    p.add_argument("--out",type=Path,default=REPORT)
    args=p.parse_args()
    if args.command=="intake-m3":
        print(json.dumps(m3_intake(args.proof_revision,args.run_id,args.github_run_body.read_bytes()),indent=2))
        return
    if args.command=="record-unissued":
        receipt=record_unissued(args.owner,args.game,args.category,args.procedure,args.status,args.reason,
                                args.evidence,args.out/"dispositions")
        print(json.dumps(receipt,indent=2))
        return
    games=schedule(args.schedule)
    registry=nominees()
    write_json(args.out/"WEEKLY_ROSTER.json",registry)
    write_json(args.out/"ORIGINS.json",games)
    details=list(obligations(games,registry))
    with io.StringIO(newline="") as buf:
        writer=csv.DictWriter(buf,fieldnames=list(details[0]))
        writer.writeheader()
        writer.writerows(details)
        retain(args.out/"EXPECTED.csv.gz",gzip.compress(buf.getvalue().encode(),mtime=0))


if __name__=="__main__":
    main()
