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
CURRENT = REPORT/"owner-binding-v2"
REGISTRY = "COMMON-ASOF-T30-ISSUE-T15-v1"
PRODUCT = "C-M3-v1.1::rec::M3-0::base::MEAN_POINT"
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


def check_schedule(path, origins):
    """Check the first-game bindings without requiring a different week's source rows."""
    thursdays = {o["game"]: o for o in origins if o["lane"] == "THURSDAY"}
    seen = set()
    with path.open() as source:
        for row in csv.DictReader(source):
            origin = thursdays.get(row["game_id"])
            if origin is None:
                continue
            kickoff = datetime.fromisoformat(row["gameday"]+"T"+row["gametime"]).replace(tzinfo=NY)
            if (row["game_id"] in seen or row["game_type"]!="REG" or int(row["season"])!=origin["season"]
                    or int(row["week"])!=origin["week"] or row["espn"]!=origin["native_event"]
                    or row["away_team"]!=origin["away"] or row["home_team"]!=origin["home"]
                    or stamp(kickoff)!=origin["kickoff_UTC"]):
                raise ValueError("Scheduled event differs from the registered origin")
            seen.add(row["game_id"])
    if seen!=thursdays.keys():
        raise ValueError("Missing registered first game")


def nominees():
    """Owner-authored forward registrations indexed by C, independent of historical rank."""
    return json.loads((CURRENT/"WEEKLY_ROSTER.json").read_bytes())


def obligations(origins, registry, adoption):
    """Expectations are origin-specific. Technical support and owner consent are distinct."""
    for origin in origins:
        accepted = adoption["owners_by_origin"][origin["id"]]
        for entry in registry["entries"]:
            owner = entry["owner"]
            if origin["week"] > 14 and owner != "Website":
                continue
            products = [("PRIMARY_NOMINEE", entry["primary"])]
            products += [("NAMED_CHALLENGER", p) for p in entry["challengers"]]
            if entry.get("limited_experimental"):
                products.append(("LIMITED_LABEL_SHADOW", entry["limited_experimental"]))
            for role, product in products:
                if product is None:
                    state = "UNSUPPORTED"
                elif role == "LIMITED_LABEL_SHADOW":
                    state = role
                elif origin["lane"] == "WEDNESDAY" and product["id"] == PRODUCT:
                    state = "INCOMPATIBLE_NATIVE_HORIZON"
                elif owner not in accepted and origin["week"] == 13 and ((origin["lane"] == "THURSDAY" and owner == "B")
                                              or (origin["lane"] == "WEDNESDAY" and owner == "A")):
                    state = "OWNER_SELECTED_DIFFERENT_ORIGIN"
                elif owner not in accepted:
                    state = "PROPOSED_ORIGIN_UNACKNOWLEDGED"
                else:
                    state = "OWNER_ADOPTED_PREDEADLINE"
                yield dict(origin=origin["id"], lane=origin["lane"], week=origin["week"],
                           game=origin["game"], native_event=origin["native_event"], owner=owner,
                           category=entry["category"], role=role, procedure=product["id"] if product else "",
                           functional=product["functional"] if product else "", state=state,
                           cutoff_UTC=origin["cutoff_UTC"], deadline_UTC=origin["deadline_UTC"],
                           player_cases=None, original_packet=None,
                           coverage_basis="Owner product slot; eligible player count requires the actual predecision query.")


def four_owner_adoption(origin, adoption, exchanges=None):
    """Accept only explicit, intake-reviewed, immutable owner receipts before preparation."""
    records = adoption.get("owners_by_origin", {}).get(origin["id"], {})
    if set(records) != set(OWNERS):
        return False
    for owner, repo in OWNERS.items():
        record = records[owner]
        prefix = rf"https://github\.com/NickNicky19/{re.escape(repo)}/blob/[0-9a-f]{{40}}/[^?#]+"
        url = record.get("url", "")
        source_matches = bool(re.fullmatch(prefix, url))
        if record.get("owner_exchange"):
            # Cross-repository owner handoffs are archived in C's capture-time
            # receipt. A changed live comment cannot amend a prior enrollment.
            evidence = (exchanges or {}).get(record["owner_exchange"], {})
            source_matches = (evidence.get("originating_owner") == owner and evidence.get("url") == url
                              and evidence.get("author_association") == "OWNER" and
                              sha(evidence.get("body", "").encode()) == record.get("sha256"))
        if (record.get("origin") != origin["id"] or record.get("policy") != origin["policy"] or
                not source_matches or
                not re.fullmatch(r"[0-9a-f]{64}", record.get("sha256", "")) or
                utc(record["received_UTC"]) > utc(origin["prepare_UTC"])):
            return False
    return True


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


def m3_origin_state(game, binding, run, proof, last_feature, adoption=None, exchanges=None):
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
        if not adoption or not four_owner_adoption(game, adoption, exchanges):
            return "ONTIME_OWNER_SHADOW_PENDING_FOUR_OWNER_ADOPTION"
    return state


def record_unissued(owner, game, category, procedure, status, reason, evidence, receipt_dir, origin=None):
    """Append a coordinator receipt backed by an already retained C or admitted peer disposition."""
    from m3_reception_producer import git_body
    with gzip.open(CURRENT/"EXPECTED.csv.gz","rt") as file:
        rows = [r for r in csv.DictReader(file) if
                (r["owner"], r["game"], r["category"], r["procedure"]) == (owner, game, category, procedure)
                and (origin is None or r["origin"] == origin)]
    if len(rows)!=1 or status not in STATES or not reason.strip():
        raise ValueError("Unknown slot, disposition or missing reason")
    if status == "MISSED_DEADLINE" and (rows[0]["state"] != "OWNER_ADOPTED_PREDEADLINE" or
                                        datetime.now(timezone.utc) <= utc(rows[0]["deadline_UTC"])):
        raise ValueError("No elapsed adopted deadline for this slot")
    revision, path, expected_hash = evidence
    if not re.fullmatch("[a-f0-9]{40}",revision) or not path.startswith(("reports/","prospective/receipts/")):
        raise ValueError("Use an immutable existing owner receipt admitted into C")
    if sha(git_body(revision,path))!=expected_hash:
        raise ValueError("Evidence digest differs")
    slot={"origin":rows[0]["origin"],"owner":owner,"game":game,"category":category,"procedure":procedure}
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
    if run["run"]!=run_id or proof["run"]!=run_id or run["product"]!=PRODUCT:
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
    # Use the capture-time roster and owner agreement. A later receipt cannot promote a past native issue.
    catalog=index.get("weekly_forecast_owner_binding_v2", {})
    def captured_view(key):
        obj=catalog[key]
        payload=git_body(commit,obj["path"])
        if sha(payload)!=obj["SHA256"]:
            raise ValueError("Capture-time origin binding differs")
        return json.loads(payload)
    origins=captured_view("origins") if catalog else []
    games=[g for g in origins if g.get("C_reserved_run")==run_id and g["game"]==run["event"]["game_id"]
           and str(run["event"]["native_event_id"])==g["native_event"]]
    if games:
        if len(games)!=1:
            raise ValueError("Multiple registered origins for this M3 run")
        game=games[0]
        adoption=captured_view("origin_adoptions")
    else:
        # Older and separately issued native originals keep their own event binding.
        calendar=json.loads(git_body(commit,str((REPORT/"ORIGINS.json").relative_to(ROOT))))
        native_games=[g for g in calendar if g["game"]==run["event"]["game_id"]
                      and g["native_event"]==str(run["event"]["native_event_id"])]
        if len(native_games)!=1:
            raise ValueError("Unbound native game or event")
        game=dict(native_games[0],id=run_id)
        adoption=None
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
    exchanges = captured_view("sources").get("owner_exchange", {}) if adoption else None
    state=m3_origin_state(game,binding,run,proof,manifest["source_record_proposal"]["information_cutoff_utc"],
                          adoption,exchanges)
    return dict(state=state,origin=game["id"],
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
    prepare.add_argument("schedule",type=Path,nargs="?",help="Optional current schedule to check against the registered Thursday games")
    check=commands.add_parser("intake-m3")
    check.add_argument("proof_revision")
    check.add_argument("run_id")
    check.add_argument("github_run_body",type=Path)
    close=commands.add_parser("record-unissued")
    close.add_argument("owner",choices=OWNERS)
    close.add_argument("game")
    close.add_argument("--origin",help="Exact origin ID, required for ambiguous slate-level obligations")
    close.add_argument("category")
    close.add_argument("procedure")
    close.add_argument("status",choices=sorted(STATES))
    close.add_argument("reason")
    close.add_argument("evidence",nargs=3,metavar="REFERENCE",help="Immutable C revision, receipt path and SHA256")
    p.add_argument("--out",type=Path,default=CURRENT)
    args=p.parse_args()
    if args.command=="intake-m3":
        print(json.dumps(m3_intake(args.proof_revision,args.run_id,args.github_run_body.read_bytes()),indent=2))
        return
    if args.command=="record-unissued":
        receipt=record_unissued(args.owner,args.game,args.category,args.procedure,args.status,args.reason,
                                args.evidence,args.out/"dispositions",args.origin)
        print(json.dumps(receipt,indent=2))
        return
    origins=json.loads((CURRENT/"ORIGINS.json").read_bytes())
    if args.schedule:
        check_schedule(args.schedule,origins)
    args.out.mkdir(parents=True,exist_ok=True)
    for name in ("WEEKLY_ROSTER.json","ORIGINS.json","ORIGIN_ADOPTIONS.json"):
        retain(args.out/name,(CURRENT/name).read_bytes())
    adoption=json.loads((CURRENT/"ORIGIN_ADOPTIONS.json").read_bytes())
    details=list(obligations(origins,nominees(),adoption))
    with io.StringIO(newline="") as buf:
        writer=csv.DictWriter(buf,fieldnames=list(details[0]))
        writer.writeheader()
        writer.writerows(details)
        retain(args.out/"EXPECTED.csv.gz",gzip.compress(buf.getvalue().encode(),mtime=0))


if __name__=="__main__":
    main()
