"""Response policy shared by frozen replay and current live retrieval."""
import time
from .policy import decide


class RetrievalResponses:
    def ask(self, text, choice=None):
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            raise ValueError('请输入1至500字的问题。')
        text = text.strip()
        start = time.perf_counter()
        if self.mode == 'replay':
            if text not in self.recorded:
                raise ValueError('实验回放仅支持已记录问题。请选择示例；接入冻结权重后才能询问新问题。')
            row = self.recorded[text]
        else:
            scores = (self.encoder.encode([text]) @ self.docs.T)[0].tolist()
            order = sorted(range(len(self.kb)), key=lambda i: (-scores[i], self.kb[i]['faq_id']))
            row = {'ranked_ids': [self.kb[i]['faq_id'] for i in order], 'scores': [scores[i] for i in order]}
        policy = self.protocol['policy']
        decision = decide(row, policy['threshold'], policy['margin'])
        action = decision['action']
        result = {'action': action, 'mode': self.mode, 'candidates': [], 'answer': None,
                  'scores': row['scores'][:3], 'top_ids': row['ranked_ids'][:3],
                  'elapsed_ms': round((time.perf_counter()-start)*1000, 2)}
        if choice is not None:
            if action != 'clarify' or choice not in decision['ids']:
                raise ValueError('只能选择本次澄清提供的候选问题。')
            result.update(action='chosen', answer=self.by_id[choice])
        elif action == 'answer':
            result['answer'] = self.by_id[decision['ids'][0]]
        elif action == 'clarify':
            result['candidates'] = [{'faq_id': f, 'question': self.by_id[f]['question']} for f in decision['ids']]
        return result

