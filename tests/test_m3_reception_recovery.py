"""Exercise recovery and publication guards without fitting, inference or network."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import m3_reception_producer as producer


class ProducerTest(unittest.TestCase):
    def test_closed_registration_precedes_account_or_inference(self):
        with patch.object(producer,'git_body',return_value=b'{"focused_over_policy_v1":{"active_producer_registration":null}}'):
            with self.assertRaisesRegex(ValueError,'No matching active producer registration'):
                producer.produce(None,'draft',registration=None)

    def test_write_once_idempotence_and_conflict(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'snapshots'/'original'
            producer.write_once(path,b'original')
            producer.write_once(path,b'original')
            with self.assertRaisesRegex(ValueError,'Immutable recovery destination conflict'):
                producer.write_once(path,b'changed')
            self.assertEqual(path.read_bytes(),b'original')
            self.assertEqual(list(path.parent.iterdir()),[path])

    def test_parked_account_is_not_restored_as_open(self):
        record=json.loads((producer.ROOT/(producer.REPORT+'PRODUCER_CHECKPOINT.json')).read_bytes())
        self.assertEqual((record['state'],record['fit_attempts'],record['remaining_spend_authority']),
                         ('CLOSED_UNOPENED',0,0))
        self.assertIsNone(record['active_run'])
        self.assertIsNone(record['immutable_current_envelope'])

    def test_proof_reopens_the_actual_received_wire(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'capture_completed.http'
            wire=b'HTTP/1.1 200 OK\r\n\r\n{"id":1}'
            path.write_bytes(wire)
            slot={'state':'RECEIVED','SHA256':producer.sha(wire),'received_bytes':len(wire)}
            window=SimpleNamespace(work=path.parent,state=lambda:{'reads':{'capture_completed':slot}})
            self.assertEqual(producer.received_body(window,'capture_completed'),b'{"id":1}')
            path.write_bytes(wire.replace(b'1}',b'2}'))
            with self.assertRaisesRegex(ValueError,'Missing metered receipt'):
                producer.received_body(window,'capture_completed')

    def test_preissue_handoff_uses_attended_owner_response_and_reuses_spent_read(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work/'ATTENDED_HANDOFF.json').write_text('{"website":{"website_preissue_comment_id":91}}')
            state = {'reads': {}}
            window = SimpleNamespace(work=work, state=lambda: state, check=lambda *a, **k: None)
            cohort = SimpleNamespace(event={'native_event_id': '401'}, admitted_by='unused')
            handoff = {'game': '401', 'product': producer.PRODUCT, 'registry': {}, 'catalog': {},
                       'owner_verification': {'owner_statement': 'Verified the model and query.'}}
            url = 'https://github.com/NickNicky19/nicks-expert-nfl-picks/pull/1#issuecomment-91'
            comment = {'author_association': 'OWNER', 'html_url': url,
                       'body': 'Published admission.\n```json\n'+json.dumps(handoff)+'\n```'}
            wire = b'HTTP/1.1 200 OK\r\n\r\n' + json.dumps(comment).encode()

            def receive(_, slot, endpoint):
                self.assertEqual(endpoint, 'repos/NickNicky19/nicks-expert-nfl-picks/issues/comments/91')
                (work/(slot+'.http')).write_bytes(wire)
                state['reads'][slot] = {'state': 'RECEIVED', 'SHA256': producer.sha(wire), 'received_bytes': len(wire)}

            with patch('m3_reception_delivery_io.github_read', side_effect=receive) as operation, \
                 patch('m3_reception_delivery_manual.consume_registration') as consume:
                producer.website_admission(window, cohort)
                producer.website_admission(window, cohort)
                self.assertEqual(operation.call_count, 1)
                reviewed = consume.call_args.args[1]['owner_verification']
                self.assertEqual((reviewed['locator'], reviewed['owner_wire_sha256']), (url, producer.sha(wire)))
                (work/'website_preissue-body.json').write_text('{"different":true}')
                with self.assertRaisesRegex(ValueError, 'Immutable recovery destination conflict'):
                    producer.website_admission(window, cohort)

    def test_pending_check_keeps_its_identity_and_reserved_read_count(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            commit = '5'*40
            reads = {}
            state = {'reads': reads, 'publications': {'original': {'state': 'ACCEPTED', 'commit': commit,
                                                                    'started_UTC': '2026-12-01T10:00:00Z'}}}
            window = SimpleNamespace(work=work, state=lambda: state, check=lambda *a, **k: None)
            cohort = SimpleNamespace(issue_by='unused')
            run = {'head_sha': commit, 'id': 14, 'status': 'in_progress'}

            def put(slot, body):
                wire = b'HTTP/1.1 200 OK\r\n\r\n' + body
                (work/(slot+'.http')).write_bytes(wire)
                reads[slot] = {'state':'RECEIVED','SHA256':producer.sha(wire),'received_bytes':len(wire)}

            def receive(_, slot, endpoint):
                if slot=='find_capture_run':
                    self.assertIn('2026-12-01', endpoint)
                    put(slot, json.dumps({'workflow_runs':[run]}).encode())
                else:
                    self.assertEqual((slot, endpoint), ('capture_completed','repos/NickNicky19/NFL-forecasting-NGS-C/actions/runs/14'))
                    put(slot, json.dumps(dict(run, status='completed')).encode())

            put('original', b'retained-original')
            with patch('m3_reception_delivery_io.github_read', side_effect=receive) as operation, \
                 patch('m3_reception_delivery.server_proof') as proof:
                self.assertEqual(producer.capture_proof(window,cohort)['status'],'WAITING_FOR_CAPTURE_CHECK')
                proof.assert_not_called()
                producer.capture_proof(window,cohort)
                producer.capture_proof(window,cohort)
                self.assertEqual(operation.call_count, 2)
                self.assertEqual(proof.call_args.args[2:], (commit, b'retained-original'))
