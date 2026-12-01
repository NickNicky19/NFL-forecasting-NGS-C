import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from m3_reception_delivery_window import canonical
from m3_weekly_handoff import routes
from weekly_forecast_intake import REGISTRY, timing
from weekly_matchup_acceptance import check


class WeeklyTest(unittest.TestCase):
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
