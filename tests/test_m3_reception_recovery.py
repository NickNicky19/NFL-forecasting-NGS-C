"""Exercise recovery and publication guards without fitting, inference or network."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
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
