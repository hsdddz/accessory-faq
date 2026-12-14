"""Explicit versioned model/policy binding, separate from the frozen v0.2 demo."""
import hashlib
import json
from pathlib import Path
from .core import ROOT
from .retrieval_common import RetrievalResponses


class VerifiedRetriever(RetrievalResponses):
    def __init__(self, protocol_path):
        self.protocol = json.loads(Path(protocol_path).read_text())
        required = [self.protocol['model_path'] + '/' + name for name in
                    ['model.safetensors', 'config.json', 'tokenizer.json',
                     'tokenizer_config.json', 'special_tokens_map.json', 'vocab.txt']]
        required.append(self.protocol['knowledge_base'])
        if not all(name in self.protocol['sha256'] for name in required):
            raise ValueError('Protocol must bind all model, tokenizer and knowledge files')
        for key in ['threshold', 'margin']:
            if not 0 <= self.protocol['policy'][key] <= 1:
                raise ValueError('Invalid retrieval policy')
        for name, digest in self.protocol['sha256'].items():
            if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
                raise ValueError('Retriever protocol fingerprint mismatch: ' + name)
        self.mode = 'live'
        self.kb = json.loads((ROOT / self.protocol['knowledge_base']).read_text())
        self.by_id = {r['faq_id']: r for r in self.kb}
        from .neural import Encoder
        import torch
        torch.set_num_threads(4)
        self.encoder = Encoder(ROOT / self.protocol['model_path'], 'cpu')
        self.docs = self.encoder.encode([r['question'] for r in self.kb])

    def status(self):
        return {'mode': self.mode, 'model': self.protocol['name'],
                **self.protocol['policy'], 'faq_count': len(self.kb),
                'trained_on_v03': True, 'independent_test': False}

    def examples(self):
        return []
