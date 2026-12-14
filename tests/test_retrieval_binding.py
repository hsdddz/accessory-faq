import json,tempfile,unittest
from pathlib import Path
from faq.retrieval import VerifiedRetriever

class RetrievalBindingTests(unittest.TestCase):
    def test_missing_model_fingerprint_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'protocol.json';p.write_text(json.dumps({'model_path':'models/example','knowledge_base':'data/example.json','sha256':{}}))
            with self.assertRaisesRegex(ValueError,'bind all'):VerifiedRetriever(p)
    def test_changed_model_rejected_before_loading(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'protocol.json';protocol=json.loads(Path('configs/single_adapt_protocol.json').read_text());protocol['sha256'][protocol['model_path']+'/model.safetensors']='0'*64;p.write_text(json.dumps(protocol))
            with self.assertRaisesRegex(ValueError,'fingerprint mismatch'):VerifiedRetriever(p)
