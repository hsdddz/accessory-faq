const $ = id => document.getElementById(id);
let session = null;
let busy = false;
let ready = false;
let composing = false;
let guideGroups = [];
let welcomeBody = null;

function node(tag, text = '', cls) {
  const e = document.createElement(tag);
  e.textContent = text;
  if (cls)
    e.className = cls;
  return e;
}

function scrollEnd() {
  requestAnimationFrame(() => {
    $('thread').scrollTop = $('thread').scrollHeight;
  });
}

function message(role, text) {
  const item = node('article', '', `message ${role}`);
  item.setAttribute('aria-label', role === 'user' ? '你的消息' : '客服回复');
  const avatar = node('span', role === 'user' ? '你' : '配', 'avatar');
  avatar.setAttribute('aria-hidden', 'true');
  const body = node('div', '', 'content');
  body.append(node('span', role === 'user' ? '你' : '配件小站', 'speaker'));
  if (text)
    body.append(node('p', text));
  item.append(avatar, body);
  $('messages').append(item);
  scrollEnd();
  return { item, body };
}

function renderGuide(body, groups) {
  const box = node('section', '', 'guide');
  box.setAttribute('aria-label', '全部问题导引');
  box.append(node('h3', '全部问题 · ' + groups.reduce((n, g) => n + g.questions.length, 0) + ' 条'), node('p', '按分类展开选择，也可以搜索或直接提问。', 'condition'));
  const search = node('input', '', 'guide-search');
  search.type = 'search';
  search.placeholder = '搜索问题，例如：发货、发票、退款';
  search.setAttribute('aria-label', '搜索导引问题');
  box.append(search);
  const entries = [];
  groups.forEach(group => {
    const detail = node('details');
    const summary = node('summary', group.category + ' · ' + group.questions.length + ' 个问题');
    detail.append(summary);
    const list = node('div', '', 'guide-list');
    const buttons = [];
    group.questions.forEach(q => {
      const b = node('button', q.question);
      b.type = 'button';
      b.onclick = () => send(q.question, null, null, q.faq_id);
      list.append(b);
      buttons.push({ button: b, text: q.question + ' ' + q.conditions });
    });
    detail.append(list);
    box.append(detail);
    entries.push({ detail, buttons, category: group.category });
  });
  const empty = node('p', '没有找到匹配的问题，可以直接在下方提问。', 'guide-empty');
  empty.hidden = true;
  box.append(empty);
  search.oninput = () => {
    const term = search.value.trim().toLowerCase();
    let total = 0;
    entries.forEach(entry => {
      let count = 0;
      entry.buttons.forEach(item => {
        item.button.hidden = !!term && !(item.text + ' ' + entry.category).toLowerCase().includes(term);
        if (!item.button.hidden)
          count++;
      });
      entry.detail.hidden = count === 0;
      entry.detail.open = !!term && count > 0;
      total += count;
    });
    empty.hidden = total !== 0;
  };
  body.append(box);
  update();
}

function welcome() {
  const m = message('assistant', '');
  welcomeBody = m.body;
  m.body.append(node('h2', '你好，有什么可以帮你？', 'welcome-title'), node('p', '可以直接输入问题，也可以从下方导引选择。随时输入“帮助”或点击“全部问题”，就能再次打开导引。'));
  if (guideGroups.length)
    renderGuide(m.body, guideGroups);
  scrollEnd();
}

function update() {
  $('send').disabled = !ready || busy || !$('query').value.trim();
  $('reset').disabled = busy;
  $('reset-mobile').disabled = busy;
  $('help').disabled = busy || !ready;
  document.querySelectorAll('#quick button, .options button, .guide button').forEach(b => b.disabled = busy || !ready);
}

function resize() {
  const q = $('query');
  q.style.height = 'auto';
  q.style.height = Math.min(q.scrollHeight, 160) + 'px';
  update();
}

async function api(path, data) {
  const r = await fetch(path, data ? {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  } : {});
  const j = await r.json();
  if (!r.ok)
    throw Error(j.error || '请求失败');
  return j;
}

function renderEvidence(body, r, answers) {
  const detail = node('details', '', 'evidence');
  detail.append(node('summary', '答复依据'));
  const routes = {
    guide: '问题导引',
    guide_selection: '你选择的导引问题',
    conversation_rules: '交流规则',
    business_conditions: '业务条件确认',
    encoder_fallback: '语义检索',
    reranked_fallback: '语义检索与候选复核',
    user_selected_faq: '你选择的问题',
    multi_request: '逐项处理',
    capability_boundary: '服务范围说明'
  };
  let evidence = '处理方式：' + (routes[r.route] || r.route || '客服流程');
  if (answers.length)
    evidence += '；知识条目：' + answers.map(a => a.faq_id + ' · ' + a.question).join('；');
  if (r.top_ids?.length)
    evidence += '；候选匹配分数：' + r.top_ids.map((f, i) => f + ' ' + r.scores[i].toFixed(4)).join('、') + '。匹配分数不是正确概率。';
  detail.append(node('p', evidence));
  body.append(detail);
}

function renderReply(text, r) {
  const m = message('assistant', '');
  const answers = r.answers?.length ? r.answers : (r.answer ? [r.answer] : []);
  const answerBeforeQuestion = r.action === 'clarify' && answers.length > 0;
  if (r.message && !answerBeforeQuestion)
    m.body.append(node('p', r.message));
  answers.forEach((a, i) => {
    if (answers.length > 1)
      m.body.append(node('p', (i + 1) + ' · ' + (a.request_label || a.question), 'condition'));
    m.body.append(node('p', a.answer), node('p', '适用条件：' + a.conditions, 'condition'));
  });
  if (r.message && answerBeforeQuestion)
    m.body.append(node('p', r.message));
  if (r.candidates?.length) {
    const opts = node('div', '', 'options');
    r.candidates.forEach(c => {
      const b = node('button', c.question);
      b.type = 'button';
      b.onclick = () => send(text, c.faq_id, c.question);
      opts.append(b);
    });
    m.body.append(opts, node('p', '选项可以反复点击；重新选择会从这条追问继续。', 'option-note'));
  }
  if (r.guide)
    renderGuide(m.body, r.guide);
  renderEvidence(m.body, r, answers);
}

async function send(text, choice = null, label = null, guideId = null) {
  if (!ready || busy || !text.trim())
    return;
  busy = true;
  message('user', label || text);
  if (!choice) {
    $('query').value = '';
    resize();
  }
  update();
  const pending = message('assistant', '');
  pending.body.append(node('p', '正在回复', 'waiting'));
  $('status').textContent = '正在回复…';
  try {
    const r = await api('/api/ask', {
      text, session, ...(choice ? { choice } : {}), ...(guideId ? { guide_id: guideId } : {})
    });
    session = r.session;
    pending.item.remove();
    renderReply(text, r);
    $('status').textContent = '可以继续发送消息';
  } catch (e) {
    pending.item.remove();
    const m = message('assistant', '');
    m.body.append(node('p', '这条消息未能完成处理：' + e.message, 'error'), node('p', '请重新描述问题后发送；若会话已失效，可以开始新对话。', 'condition'));
    if (!choice && !$('query').value)
      $('query').value = text;
    $('status').textContent = '请求未完成，可以重试';
  } finally {
    busy = false;
    resize();
    update();
    scrollEnd();
    $('query').focus();
  }
}

function reset() {
  if (busy)
    return;
  session = null;
  $('query').value = '';
  $('messages').replaceChildren();
  welcome();
  $('status').textContent = ready ? '已开始新对话' : '服务尚未连接';
  resize();
  $('query').focus();
}

$('form').onsubmit = e => {
  e.preventDefault();
  if (!composing)
    send($('query').value.trim());
};
$('query').oninput = resize;
$('query').addEventListener('compositionstart', () => composing = true);
$('query').addEventListener('compositionend', () => composing = false);
$('query').onkeydown = e => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !composing && e.keyCode !== 229) {
    e.preventDefault();
    send($('query').value.trim());
  }
};
$('reset').onclick = reset;
$('reset-mobile').onclick = reset;
$('help').onclick = () => send('帮助');

welcome();

async function connect() {
  try {
    const s = await api('/api/status');
    if (s.mode !== 'customer')
      throw Error('当前端口未运行新版客服服务');
    guideGroups = await api('/api/guide');
    if (welcomeBody)
      renderGuide(welcomeBody, guideGroups);
    ready = true;
    $('status').textContent = s.reranking ? '已连接 · 已启用候选复核' : '已连接 · 有问题随时说';
    update();
    const examples = ['什么时候发货', '我想修改收货地址', '付款失败怎么办', '发票需要哪些信息'];
    examples.forEach(text => {
      const b = node('button', text);
      b.type = 'button';
      b.onclick = () => send(text);
      $('quick').append(b);
    });
    update();
  } catch (e) {
    ready = false;
    $('status').textContent = '连接失败，请刷新重试';
    message('assistant', '暂时无法连接客服服务：' + e.message);
    update();
  }
}
connect();
