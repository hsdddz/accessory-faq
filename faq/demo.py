"""Local-only FAQ demo: honest recorded replay or verified frozen live model."""
import argparse
import hashlib
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from .core import ROOT
from .dataset import verify_freeze
from .retrieval_common import RetrievalResponses
from .server import handler_for

class Demo(RetrievalResponses):
    def __init__(self, mode='replay', model_path=None):
        self.mode = mode
        self.report = json.loads((ROOT/'outputs/final_test_report_user_supplied.json').read_text())
        self.protocol = self.report['protocol']
        assert verify_freeze() == self.protocol['data_freeze'], 'Frozen data mismatch'
        self.kb = json.loads((ROOT/'data/knowledge_base.json').read_text())
        self.by_id = {r['faq_id']: r for r in self.kb}
        self.rows = json.loads((ROOT/'outputs/imported_final_predictions/final_test_predictions_random_seed42.json').read_text())
        self.recorded = {r['text']: r for r in self.rows}
        if mode == 'live':
            path = Path(model_path) if model_path else ROOT/self.protocol['model_path']
            weights = path/'model.safetensors'
            if not weights.exists():
                raise ValueError('Frozen model missing. Copy random_seed42/best_model, or explicitly use --mode replay.')
            if hashlib.sha256(weights.read_bytes()).hexdigest() != self.protocol['model_sha256']:
                raise ValueError('Model hash differs from frozen protocol; refusing to use its thresholds.')
            from .neural import Encoder
            import torch
            torch.set_num_threads(4)
            self.encoder = Encoder(path, 'cpu')
            self.docs = self.encoder.encode([r['question'] for r in self.kb])
        elif mode != 'replay':
            raise ValueError('Unknown mode')

    def status(self):
        return {'mode': self.mode, 'model': 'random_seed42', 'threshold': self.protocol['policy']['threshold'],
                'margin': self.protocol['policy']['margin'], 'faq_count': len(self.kb)}

    def examples(self):
        return [{'text': r['text'], 'id': r['query_id']} for r in self.rows]


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['replay', 'live'], default='replay')
    parser.add_argument('--model-path')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    engine = Demo(args.mode, args.model_path)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), handler_for(engine))
    print(f'FAQ {args.mode}: http://127.0.0.1:{args.port}', flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
