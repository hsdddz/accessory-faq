// Test the actual page script in a simulated DOM, without a browser dependency.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const test = require('node:test');

const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'web/customer.html'), 'utf8')
  .split('<script>')[1].split('</script>')[0];

class Element {
  constructor(tag) {
    Object.assign(this, {
      tag, children: [], style: {}, value: '', textContent: '',
      disabled: false, hidden: false, scrollHeight: 100,
    });
  }
  append(...items) {
    for (const item of items) {
      item.parent = this;
      this.children.push(item);
    }
  }
  replaceChildren(...items) {
    this.children = [];
    this.append(...items);
  }
  setAttribute() {}
  addEventListener() {}
  focus() {}
  remove() {
    if (this.parent) {
      this.parent.children = this.parent.children.filter(node => node !== this);
    }
  }
}

function walk(element) {
  return [element, ...element.children.flatMap(walk)];
}

async function loadPage(respond) {
  const elements = {};
  const all = () => Object.values(elements).flatMap(walk);
  const document = {
    getElementById: id => elements[id] ??= new Element(id),
    createElement: tag => new Element(tag),
    querySelectorAll: () => all().filter(node => node.tag === 'button'),
  };
  const fetch = async (url, options) => ({
    ok: true,
    json: async () => respond(url, options),
  });
  const context = vm.createContext({ document, fetch, requestAnimationFrame: fn => fn() });
  vm.runInContext(source, context);
  await new Promise(resolve => setImmediate(resolve));
  return {
    elements,
    all,
    send: text => vm.runInContext(`send(${JSON.stringify(text)})`, context),
  };
}

test('guide filtering, help and reusable guide/clarification choices', async () => {
  const kb = JSON.parse(fs.readFileSync(path.join(root, 'data/adaptation/knowledge_base.json'), 'utf8'));
  const categories = {};
  for (const row of kb) (categories[row.category] ??= []).push(row);
  const groups = Object.entries(categories).map(([category, questions]) => ({ category, questions }));
  const calls = [];
  const clarification = {
    session: 's1', action: 'clarify', message: '请选择抬头', answer: null, answers: [],
    candidates: [
      { faq_id: 'personal', question: '个人抬头' },
      { faq_id: 'company', question: '企业抬头' },
    ],
    top_ids: [],
  };
  const page = await loadPage((url, options) => {
    if (url === '/api/status') return { mode: 'customer' };
    if (url === '/api/guide') return groups;
    const request = JSON.parse(options.body);
    calls.push(request);
    if (request.text === '帮助') {
      return { session: 's1', action: 'message', message: '问题导引', guide: groups };
    }
    if (request.guide_id || request.choice) {
      const id = request.guide_id || (request.choice === 'personal' ? 'invoice_010' : 'invoice_002');
      return { session: 's1', action: 'answer', answer: kb.find(row => row.faq_id === id) };
    }
    return clarification;
  });
  const guide = page.all().find(node => node.className === 'guide');
  assert(guide);
  const buttons = walk(guide).filter(node => node.tag === 'button');
  assert.equal(buttons.length, 80);
  assert(buttons.every(button => !button.disabled));

  const search = walk(guide).find(node => node.tag === 'input');
  const empty = walk(guide).find(node => node.className === 'guide-empty');
  assert.equal(empty.hidden, true);
  search.value = '发票';
  search.oninput();
  assert(buttons.some(button => button.hidden));
  assert(buttons.some(button => !button.hidden));
  assert.equal(empty.hidden, true);
  search.value = '没有任何匹配的特殊搜索词';
  search.oninput();
  assert(buttons.every(button => button.hidden));
  assert.equal(empty.hidden, false);
  search.value = '';
  search.oninput();
  assert(buttons.every(button => !button.hidden));
  assert.equal(empty.hidden, true);

  await buttons[0].onclick();
  await buttons[0].onclick();
  assert.equal(calls.at(-1).guide_id, groups[0].questions[0].faq_id);
  assert(!buttons[0].disabled);

  await page.send('发票要填什么');
  const options = page.all().find(node => node.className === 'options').children;
  await options[0].onclick();
  await options[1].onclick();
  await options[0].onclick();
  assert.deepEqual(calls.slice(-3).map(request => request.choice), ['personal', 'company', 'personal']);
  assert(options.every(button => !button.disabled));
  await page.send('帮助');
  assert.equal(page.all().filter(node => node.className === 'guide').length, 2);
});

test('available answer precedes the clarification question and buttons', async () => {
  const fixture = {
    session: 'test', action: 'clarify', route: 'multi_request',
    message: '请问购买的是现货还是预售商品？', answer: null,
    answers: [{
      faq_id: 'payment_001', question: '店铺支持哪些支付方式？',
      answer: '支持微信支付和支付宝。', conditions: '咨询支付渠道',
    }],
    candidates: [
      { faq_id: 'option1', question: '普通现货' },
      { faq_id: 'option2', question: '预售商品' },
    ],
    top_ids: [],
  };
  const page = await loadPage(url => {
    if (url === '/api/status') return { mode: 'customer' };
    if (url === '/api/guide') return [{ category: '支付', questions: fixture.answers }];
    return fixture;
  });
  await page.send('可以怎么付款？付款完之后什么时候发货');
  const body = page.elements.messages.children.at(-1).children[1];
  const answerAt = body.children.findIndex(node => node.textContent === '支持微信支付和支付宝。');
  const questionAt = body.children.findIndex(node => node.textContent === fixture.message);
  const optionsAt = body.children.findIndex(node => node.className === 'options');
  assert(answerAt >= 0 && answerAt < questionAt && questionAt < optionsAt);
  assert.equal(body.children[optionsAt].children.length, 2);
});

test('optional reranking is identified without presenting scores as probabilities', async () => {
  const page = await loadPage(url => {
    if (url === '/api/status') return { mode: 'customer', reranking: true };
    if (url === '/api/guide') return [];
    return { session: 's1', action: 'answer', route: 'reranked_fallback',
      answer: { faq_id: 'delivery_003', question: '物流不更新怎么办', answer: '请联系售后核实。' },
      top_ids: ['delivery_003'], scores: [.55] };
  });
  assert.equal(page.elements.status.textContent, '已连接 · 已启用候选复核');
  await page.send('物流一直没更新');
  const evidence = page.all().filter(node => node.tag === 'p').map(node => node.textContent).join('\n');
  assert(evidence.includes('语义检索与候选复核'));
  assert(evidence.includes('匹配分数不是正确概率'));
});
