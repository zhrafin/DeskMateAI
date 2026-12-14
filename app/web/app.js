const $ = id => document.getElementById(id);
const eye = '<rect x="48" y="45" width="29" height="44" rx="13" fill="currentColor"/><rect x="123" y="45" width="29" height="44" rx="13" fill="currentColor"/>';
const arc = '<path d="M48 71q14-28 29 0m46 0q14-28 29 0"/>';
const mouth = '<path d="M91 104q9 8 18 0"/>';
const heart = '<path fill="currentColor" stroke="none" d="M62 83C22 57 53 39 62 55c10-16 40 2 0 28m76 0c-40-26-9-44 0-28 10-16 40 2 0 28"/>';
const faces = {
  NEUTRAL: [eye, mouth, 'blink'],
  HAPPY: [arc, '<path d="M85 99q15 22 30 0z" fill="currentColor"/>', 'float'],
  LOVE: [heart, '<path d="M86 102q14 15 28 0"/>', 'float'],
  SURPRISED: ['<ellipse cx="62" cy="64" rx="18" ry="22"/><ellipse cx="138" cy="64" rx="18" ry="22"/>', '<circle cx="100" cy="104" r="8"/>'],
  ANGRY: ['<path d="m45 52 34 13m42 0 34-13"/><path d="M52 68h23v10H52zm73 0h23v10h-23z" fill="currentColor"/>', '<path d="M89 108q11-10 22 0"/>'],
  SLEEPY: ['<path d="M48 66q14 16 29 0m46 0q14 16 29 0"/>', '<path d="M94 104h12m53-56h12l-12 12h12"/>'],
  LOOK_LEFT: ['<g transform="translate(-16 0)">' + eye + '</g>', mouth, 'blink'],
  LOOK_RIGHT: ['<g transform="translate(16 0)">' + eye + '</g>', mouth, 'blink'],
  SAD: ['<path d="M46 68q18 4 30-15m48 0q12 19 30 15"/><path d="M54 77h18m56 0h18"/>', '<path d="M87 111q13-17 26 0"/>'],
  DIZZY: ['<path d="m51 54 22 24m0-24L51 78m76-24 22 24m0-24-22 24"/>', '<path d="M86 105q7-9 14 0t14 0"/>', 'float'],
  WINK: ['<path d="M48 71q14-24 29 0"/><rect x="123" y="45" width="29" height="44" rx="13" fill="currentColor"/>', '<path d="M91 104q12 9 20-3"/>'],
  FOCUS: ['<rect x="45" y="56" width="35" height="21" rx="6"/><rect x="120" y="56" width="35" height="21" rx="6"/><path d="M59 65h7m68 0h7"/>', '<path d="M91 104h18"/>', 'blink'],
};
const categories = {
  preferred_name: 'Preferred name', preferred_language: 'Preferred language',
  communication_preference: 'Communication preference', academic_interest: 'Academic interest',
  programming_interest: 'Programming interest', learning_goal: 'Learning goal',
  current_project: 'Current project', personal_preference: 'Personal preference',
};

function face(element, expression, animate = false) {
  const [eyes, detail, motion = ''] = faces[expression] || faces.NEUTRAL;
  // All SVG fragments above are local constants. Model text never enters markup.
  element.innerHTML = '<svg viewBox="0 0 200 140" fill="none" stroke="currentColor" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<g class="' + (animate ? motion : '') + '">' + eyes + '</g>' + detail + '</svg>';
}

let expressionTimer;
function display(expression = 'NEUTRAL', duration = 0) {
  window.clearTimeout(expressionTimer);
  const selected = Object.hasOwn(faces, expression) ? expression : 'NEUTRAL';
  $('mood').textContent = selected.replaceAll('_', ' ');
  $('main-face').setAttribute('aria-label', $('mood').textContent + ' expression');
  face($('main-face'), selected, true);
  if (selected !== 'NEUTRAL') expressionTimer = window.setTimeout(() => display(), duration);
}

async function request(path, method = 'GET', data) {
  const headers = { 'X-DeskMate-Request': '1' };
  if (data !== undefined) headers['Content-Type'] = 'application/json';
  let result;
  try {
    result = await fetch(path, { method, headers, body: data === undefined ? undefined : JSON.stringify(data) });
  } catch {
    throw new Error('Could not connect to DeskMate. Check your connection and try again.');
  }
  const payload = await result.json().catch(() => ({}));
  if (!result.ok) {
    const error = new Error(payload.error?.message || 'DeskMate could not complete the request.');
    error.code = payload.error?.code;
    throw error;
  }
  return payload;
}

let active;
let resetting = false;
let configured = false;
let enabled = false;
let changingMemory = false;
let generation = 0;

function syncSend() {
  $('send').disabled = !configured || !!active || resetting;
}

function emptyChat() {
  const empty = document.createElement('p');
  empty.className = 'empty';
  const title = document.createElement('strong');
  title.textContent = 'What’s on your desk today?';
  empty.append(title, 'Ask a question, share a win or work through an idea.');
  $('messages').replaceChildren(empty);
}

function appendMessage(role, text, expression) {
  const list = $('messages');
  list.querySelector('.empty')?.remove();
  const bubble = document.createElement('article');
  bubble.className = 'bubble ' + role;
  if (expression) {
    const tag = document.createElement('div');
    tag.className = 'bubble-tag';
    const mini = document.createElement('span');
    mini.className = 'mini';
    face(mini, expression);
    tag.append(mini, expression.replaceAll('_', ' '));
    bubble.append(tag);
  }
  const content = document.createElement('p');
  content.textContent = text;
  bubble.append(content);
  list.append(bubble);
  while (list.children.length > 100) list.firstElementChild.remove();
  list.scrollTop = list.scrollHeight;
}

function memoryNotice(results) {
  const messages = {
    saved: 'Saved', unchanged: 'Already saved', deleted: 'Deleted', missing: 'No saved memory',
    approval_required: 'Please confirm in Memory', rejected: 'Memory change declined', limit: 'Memory limit reached',
  };
  return results.map(result => messages[result.status] + ' · ' + categories[result.category]).join(' | ');
}

$('chat-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (active || resetting || !configured) return;
  const input = $('message');
  const message = input.value.trim();
  if (!message || message.length > 2000) {
    $('chat-status').textContent = 'Enter a message of 1–2,000 characters.';
    return;
  }
  const turn = generation;
  input.value = '';
  appendMessage('user', message);
  $('chat-status').textContent = 'DeskMate is thinking…';
  active = request('/v1/chat', 'POST', { message });
  syncSend();
  try {
    const reply = await active;
    if (turn !== generation) return;
    if (reply.context_reset) emptyChat();
    appendMessage('assistant', reply.response_text, reply.expression);
    display(reply.expression, reply.expression_duration_ms);
    $('chat-status').textContent = [reply.notice, memoryNotice(reply.memory_results)].filter(Boolean).join(' ');
    if (reply.memory_results.length && $('memory-panel').open) await reloadMemory();
  } catch (error) {
    if (turn !== generation) return;
    $('chat-status').textContent = error.message;
    if (!input.value) input.value = message;
    if (error.code === 'provider_auth') $('connection').textContent = 'Groq rejected the configured API key';
  } finally {
    active = null;
    syncSend();
  }
});

$('message').addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $('chat-form').requestSubmit();
  }
});

$('reset').addEventListener('click', async () => {
  if (resetting) return;
  resetting = true;
  generation += 1;
  $('reset').disabled = true;
  syncSend();
  display();
  $('chat-status').textContent = 'Starting a new chat…';
  try {
    await active?.catch(() => {});
    await request('/v1/chat/reset', 'POST');
    emptyChat();
    $('message').value = '';
    $('chat-status').textContent = '';
  } catch (error) {
    $('chat-status').textContent = error.message;
  } finally {
    resetting = false;
    $('reset').disabled = false;
    syncSend();
    $('message').focus();
  }
});

function showConsent(status) {
  enabled = status;
  $('consent').checked = status;
  $('memory-status').textContent = status ? 'On' : 'Off';
  $('add-memory').hidden = !status;
}

function action(label, handler, danger = false) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = danger ? 'danger' : 'quiet';
  button.textContent = label;
  button.addEventListener('click', handler);
  return button;
}

async function reloadMemory() {
  const [settings, data] = await Promise.all([request('/v1/memory/settings'), request('/v1/memory')]);
  showConsent(settings.enabled);
  const rows = $('memory-list');
  rows.replaceChildren();
  $('memory-count').textContent = data.memories.length + ' saved';
  $('clear-memory').disabled = data.memories.length === 0;
  if (!data.memories.length) rows.textContent = 'No saved memories yet.';
  for (const record of data.memories) {
    const row = document.createElement('article');
    const label = document.createElement('small');
    const value = document.createElement('p');
    const actions = document.createElement('div');
    row.className = 'memory-row';
    actions.className = 'memory-actions';
    label.textContent = categories[record.category];
    value.textContent = record.value;
    if (enabled) actions.append(action('Edit', () => {
      const input = document.createElement('input');
      input.value = record.value;
      input.maxLength = 180;
      input.setAttribute('aria-label', label.textContent);
      const save = action('Save', () => {
        if (input.value.trim()) mutateMemory('/v1/memory/' + record.id, 'PATCH', { value: input.value.trim() }, 'Memory updated.');
      });
      actions.replaceChildren(save, action('Cancel', () => {
        input.replaceWith(value);
        actions.replaceChildren(edit, remove);
      }));
      value.replaceWith(input);
      input.focus();
    }));
    const edit = actions.firstChild;
    const remove = action('Delete', () => mutateMemory('/v1/memory/' + record.id, 'DELETE', undefined, 'Memory deleted.'), true);
    actions.append(remove);
    row.append(label, value, actions);
    rows.append(row);
  }
}

async function mutateMemory(path, method, data, success) {
  if (changingMemory) return false;
  changingMemory = true;
  try {
    const result = await request(path, method, data);
    if (result.status !== 'unchanged') {
      generation += 1;
      emptyChat();
      display();
      $('chat-status').textContent = '';
    }
    $('memory-notice').textContent = result.status === 'unchanged' ? 'This fact is already saved.' : success;
    await reloadMemory();
    return true;
  } catch (error) {
    $('memory-notice').textContent = error.message;
    return false;
  } finally {
    changingMemory = false;
    $('consent').checked = enabled;
  }
}

$('open-memory').addEventListener('click', async () => {
  $('memory-notice').textContent = '';
  $('memory-panel').showModal();
  try { await reloadMemory(); }
  catch (error) { $('memory-notice').textContent = error.message; }
});
$('close-memory').addEventListener('click', () => $('memory-panel').close());
$('consent').addEventListener('change', () => {
  const status = $('consent').checked;
  mutateMemory('/v1/memory/settings', 'PUT', { enabled: status }, status ? 'Memory enabled.' : 'Memory disabled.');
});
$('clear-memory').addEventListener('click', () => {
  if (window.confirm('Permanently delete all saved memories for this browser?')) {
    mutateMemory('/v1/memory', 'DELETE', undefined, 'All saved memories cleared.');
  }
});
$('add-memory').addEventListener('submit', async event => {
  event.preventDefault();
  const value = $('memory-value').value.trim();
  if (!value) return;
  if (await mutateMemory('/v1/memory', 'POST', { category: $('category').value, value }, 'Memory saved.')) {
    $('memory-value').value = '';
  }
});
for (const [key, label] of Object.entries(categories)) $('category').add(new Option(label, key));

display();
emptyChat();
syncSend();
$('add-memory').hidden = true;
Promise.allSettled([
  request('/health').then(health => {
    configured = health.provider !== 'unconfigured';
    $('model').textContent = health.model.split('/').at(-1);
    $('connection').textContent = {
      configured: 'Service online · Groq key configured',
      unconfigured: 'Service online · Groq key required',
      mock: 'Service online · Offline test provider',
    }[health.provider];
    syncSend();
  }).catch(() => { $('connection').textContent = 'DeskMate service unavailable'; }),
  request('/v1/memory/settings').then(result => showConsent(result.enabled))
    .catch(() => { $('memory-status').textContent = 'Unavailable'; }),
]);
