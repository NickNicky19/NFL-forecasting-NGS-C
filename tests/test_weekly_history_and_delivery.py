import hashlib
import json
from pathlib import Path
import sys
import tempfile
from datetime import datetime, timezone
from unittest.mock import patch
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from m3_reception_delivery_window import canonical
from m3_weekly_handoff import routes
from weekly_forecast_intake import CURRENT, OWNERS, REGISTRY, four_owner_adoption, nominees, obligations, timing, m3_origin_state
from weekly_matchup_acceptance import check


class WeeklyTest(unittest.TestCase):
    def test_native_freshness_and_expiry_at_server_persistence(self):
        game={"cutoff_UTC":"2026-12-04T00:45Z","deadline_UTC":"2026-12-04T01:00Z",
              "kickoff_UTC":"2026-12-04T01:15Z","maximum_M3_expiry_UTC":"2026-12-04T01:10Z"}
        run={"native_source":{"observed_UTC":"2026-12-04T00:43Z"},"issued_UTC":"2026-12-04T00:50Z",
             "actual_expiry_UTC":"2026-12-04T01:00Z"}
        def state(at):
            return m3_origin_state(game,{"common_origin_policy":REGISTRY},run,{"completed_UTC":at},"2026-12-04T00:29Z")
        self.assertEqual(state("2026-12-04T00:59Z"),"ONTIME_OWNER_SHADOW_PENDING_FOUR_OWNER_ADOPTION")
        self.assertEqual(state("2026-12-04T01:00Z"),"DELIVERY_FAILURE")
        run["native_source"]["observed_UTC"]="2026-12-04T00:40Z"
        self.assertEqual(state("2026-12-04T00:59Z"),"NATIVE_ONLY")

    def test_origin_receipt_cannot_be_reused_for_a_different_lane_or_received_late(self):
        origin={"id":"fixture-Thursday","policy":REGISTRY,"prepare_UTC":"2026-12-04T00:15Z"}
        owner_receipts={owner:dict(origin=origin["id"],policy=REGISTRY,sha256="a"*64,
                                   received_UTC="2026-12-03T18:00Z",
                                   url=f"https://github.com/NickNicky19/{repo}/blob/{'b'*40}/r.json")
                        for owner,repo in OWNERS.items()}
        admission={"owners_by_origin":{origin["id"]:owner_receipts}}
        self.assertTrue(four_owner_adoption(origin,admission))
        owner_receipts["Website"]["origin"]="fixture-Wednesday"
        self.assertFalse(four_owner_adoption(origin,admission))
        owner_receipts["Website"].update(origin=origin["id"],received_UTC="2026-12-04T00:16Z")
        self.assertFalse(four_owner_adoption(origin,admission))

    def test_weekly_rows_follow_the_actual_owner_products_and_scopes(self):
        origins=json.loads((CURRENT/"ORIGINS.json").read_bytes())
        adoption=json.loads((CURRENT/"ORIGIN_ADOPTIONS.json").read_bytes())
        slots=list(obligations(origins,nominees(),adoption))
        thu=[s for s in slots if s["origin"]=="2026-W13-THU-T30"]
        a={s["category"]:s for s in thu if s["owner"]=="A" and s["role"]=="PRIMARY_NOMINEE"}
        self.assertEqual((a["rec"]["functional"],a["rec_yd"]["functional"]),("point_mean","point_median"))
        self.assertEqual({s["owner"] for s in thu if s["category"]=="nick-chart-ppr-v1" and s["state"]=="UNSUPPORTED"},set(OWNERS))
        self.assertEqual(sum(s["owner"]=="A" and s["category"]=="pass_td" for s in thu),3)
        self.assertEqual(sum(s["owner"]=="B" and s["category"]=="pass_cmp" for s in thu),2)
        self.assertEqual(len({(s["origin"],s["owner"],s["category"],s["role"],s["procedure"]) for s in slots}),len(slots))
        self.assertEqual({s["week"] for s in slots if s["lane"]=="THURSDAY"},{13,14})

    def test_three_origin_classes_preserve_late_and_native(self):
        game={"cutoff_UTC":"2026-12-04T00:45Z","deadline_UTC":"2026-12-04T01:00Z","kickoff_UTC":"2026-12-04T01:15Z"}
        def one(source="00:45",proof="01:00",policy=REGISTRY):
            return timing("2026-12-04T00:55Z","2026-12-04T"+proof+"Z","2026-12-04T"+source+"Z",game,policy)
        self.assertEqual(one(),"PRIMARY_MATCHED_ELIGIBLE")
        self.assertEqual(one(source="00:47"),"LATE_ORIGIN_SHADOW")
        self.assertEqual(one(proof="01:11"),"LATE_ORIGIN_SHADOW")
        self.assertEqual(one(policy="B_NATIVE"),"NATIVE_ONLY")
        self.assertEqual(one(proof="01:15"),"MISSED_DEADLINE")
        with self.assertRaises(ValueError):
            one(source="01:05")

    def test_asynchronous_routes_bind_recipient_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            owners={}
            for owner,repo in {"B":"NFL-forecasting-V2","website":"nicks-expert-nfl-picks"}.items():
                body=(owner+" receipt").encode()
                (work/owner).write_bytes(body)
                owners[owner]=dict(account="scoped",product="mean",valid_until_UTC="2026-12-04T01:20Z",
                    immutable_owner_source="https://github.com/NickNicky19/"+repo+"/blob/"+"1"*40+"/receipt.json",
                    wire_file=owner,wire_sha256=hashlib.sha256(body).hexdigest(),bytes=len(body))
            handoff={"mode":"PUBLISHED_OWNER_ROUTES_V1","owners":owners}
            binding={"product":"mean","handoff":handoff,"cohort":{"issue_by":"2026-12-04T01:00Z"}}
            state={"owner_route_sha256":hashlib.sha256(canonical(handoff)).hexdigest()}
            self.assertEqual(routes(work,binding,state),owners)
            (work/"B").write_bytes(b"another owner's file")
            with self.assertRaises(ValueError):
                routes(work,binding,state)

    def test_successor_ledger_carries_preparation_and_cannot_reopen(self):
        from m3_reception_account import open_registered
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); run="C-HYPOTHETICAL-TEST"; folder=root/"private"/run
            folder.mkdir(parents=True,mode=0o700)
            product="C-M3-v1.1::rec::M3-0::base::MEAN_POINT"
            previous=canonical({"state":"CLOSED_UNOPENED","final_C_CPU_seconds_carry":"61.585681","remaining_spend_authority":0})
            h=lambda raw: hashlib.sha256(raw).hexdigest()
            old=dict(revision="1"*40,path="old",sha256=h(previous))
            resolved="NEW_ACCOUNT_ORIGINAL_LEDGER_REMAINS_MISSING"
            website={"immutable_owner_source":"test-website-original","wire_sha256":h(b"test website decision")}
            acceptance=dict(disposition="ACCEPT_DISTINCT_SUCCESSOR",predecessor_sha256=h(previous),
                            product=product,runs=[run],owner_url=website["immutable_owner_source"],owner_sha256=website["wire_sha256"])
            prior_decision=dict(ledger_resolution=resolved,predecessor_sha256=h(previous),account="test-account",
                                run=run,closed_budget_transfer=False)
            decision=canonical(dict(**prior_decision,website_predecessor_acceptance=acceptance))
            prep=dict(run=run,account="test-account",fit_claims=[],uncertain_fit_claims=[],source_logical=1,source_wire=2,
                meter_boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),cpu_meter_baseline_usec=400,
                prior=[9,12,512,2,1,100],precounter_CPU_provision_s=1,opened_UTC="2026-12-04T00:10Z",operations={})
            (folder/"PREPARATION_ACCOUNT.json").write_bytes(canonical(prep))
            binding=dict(opening=dict(decision="AUTHORIZED_SUCCESSOR",predecessor=old,ledger_resolution=resolved,
                         resolution_binding=dict(revision="2"*40,path="decision",sha256=h(decision)),
                         preparation_sha256=h(canonical(prep)),remaining_projection=dict(CPU_s=180,wall_s=1000)),
                         cohort=dict(run=run,draft_by="2026-12-04T00:30Z",issue_by="2026-12-04T01:00Z"),
                         account_approval="test-account",product=product,
                         amendment={"window_UTC":{"open":"2026-12-04T00:15Z","close":"2026-12-04T01:15Z"}},
                         worker=dict(completion_CPU_s=75,completion_wall_s=600,CPU_s=300,active_wall_s=3600),handoff={"owners":{"website":website}})
            with patch("m3_reception_delivery_window.ROOT",root), patch("m3_reception_account.utc",return_value=datetime(2026,12,4,0,16,tzinfo=timezone.utc)), \
                 patch("m3_reception_delivery_window.cpu_counter",return_value=500), patch("m3_weekly_handoff.routes"), \
                 patch("m3_reception_producer.git_body",side_effect=lambda rev,path:{"old":previous,"decision":decision}[path]):
                open_registered(folder,binding)
                self.assertEqual(json.loads((folder/"ACCOUNT.json").read_text())["prior"],prep["prior"])
                with self.assertRaises(FileExistsError):
                    open_registered(folder,binding)
                self.assertFalse((folder/"FIT_ATTEMPT.json").exists())

    def test_corrected_control_and_provider_do_not_cross_strata(self):
        row=dict(game="g",player="p",category="pass_int",batch="b",corrected_input_version="v",
                 base_source_binding="fixture-base",factor_trace_binding="fixture-factor",base=2.0,corrected_factor=.8,
                 base_source="provider",raw_provider=2.0,corrected_control_point=1.6,
                 views={"alpha_1":{"factor":.8,"forecast":1.6},"alpha_0_5":{"factor":.9,"forecast":1.8},
                        "alpha_0":{"factor":1.,"forecast":2.}})
        self.assertEqual(check([row]),{"eligible":1,"provider":1,"fallback":0})
        with self.assertRaisesRegex(ValueError,"corrected-control"):
            check([{**row,"corrected_control_point":2.0}])
        with self.assertRaisesRegex(ValueError,"partition"):
            check([{**row,"base_source":"fallback"}])
