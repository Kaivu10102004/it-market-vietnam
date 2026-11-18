const form = document.querySelector('#crawl-form');
const start = document.querySelector('#start');
const stop = document.querySelector('#stop');
const sourceList = document.querySelector('#sources');
const connection = document.querySelector('#connection');
const formError = document.querySelector('#form-error');
const download = document.querySelector('#download');
const sourceRows = new Map();
const statusLabels = {
  idle: 'Chưa chạy', available: 'Sẵn sàng', unavailable: 'Cần cấu hình', queued: 'Đang chờ',
  running: 'Đang chạy', done: 'Hoàn tất', partial: 'Hoàn tất một phần',
  error: 'Có lỗi', cancelled: 'Đã dừng', skipped: 'Bỏ qua',
};
const clock = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
});
const number = new Intl.NumberFormat('vi-VN');
let connected = false;
let pending = false;
let active = false;
let stopping = false;
let renderedLatest = '';
let renderedLog = '';

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function setBadge(node, state) {
  node.dataset.state = state;
  setText(node, statusLabels[state]);
}

function checkedSources() {
  return Array.from(sourceRows.entries())
    .filter(([, row]) => row.available && row.checkbox.checked)
    .map(([id]) => id);
}

function updateControls() {
  start.disabled = !connected || active || pending || checkedSources().length === 0;
  stop.hidden = !active;
  stop.disabled = !connected || pending || stopping;
  setText(stop, stopping ? 'Đang dừng…' : 'Dừng');
  for (const row of sourceRows.values()) row.checkbox.disabled = !row.available || active || pending;
  for (const field of form.querySelectorAll('input, select')) field.disabled = active || pending;
}

function renderSources(sources, progress) {
  if (!sourceRows.size) sourceList.replaceChildren();
  for (const source of sources) {
    if (!sourceRows.has(source.id)) {
      const row = element('li', undefined, 'source-row');
      const checkbox = element('input');
      checkbox.type = 'checkbox';
      checkbox.checked = source.available && !source.historical;
      checkbox.addEventListener('change', updateControls);
      const label = element('label');
      const name = element('span');
      name.append(element('span', source.name, 'source-label'), element('span', source.description, 'source-description'));
      label.append(checkbox, name);
      const badge = element('span', undefined, 'badge');
      const detail = element('p', undefined, 'source-progress');
      const stats = element('p', undefined, 'source-progress source-stats');
      row.append(label, badge, detail, stats);
      sourceList.append(row);
      sourceRows.set(source.id, {checkbox, badge, detail, stats, available: source.available, name: source.name});
    }
    const row = sourceRows.get(source.id);
    row.available = source.available;
    const state = progress?.[source.id];
    setBadge(row.badge, state?.status || (source.available ? 'available' : 'unavailable'));
    row.detail.hidden = !state && source.available;
    row.stats.hidden = !state || ['queued', 'skipped'].includes(state.status);
    if (state) {
      setText(row.detail, state.stop_reason || state.message);
      const stats = [
        `${number.format(state.new)} mới`,
        `${number.format(state.existing)} đã có`,
        `${number.format(state.filtered)} bị lọc`,
        `${number.format(state.unreadable)} không đọc được`,
      ];
      if (state.duplicate) stats.push(`${number.format(state.duplicate)} trùng trong lượt`);
      setText(row.stats, stats.join(' · '));
    } else if (!source.available) {
      setText(row.detail, `Cần ${source.configuration}`);
    }
  }
}

function safeLink(url) {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' && !parsed.username && !parsed.password ? parsed.href : null;
  } catch {
    return null;
  }
}

function renderLatest(jobs) {
  const signature = JSON.stringify(jobs.map(job => [job.source, job.job_id, job.collected_at]));
  if (renderedLatest === signature) return;
  renderedLatest = signature;
  const items = jobs.map(job => {
    const item = element('li');
    const url = safeLink(job.source_url);
    const title = element(url ? 'a' : 'span', job.title, 'job-link');
    if (url) {
      title.href = url;
      title.target = '_blank';
      title.rel = 'noopener noreferrer';
    }
    const metadata = [job.source, job.company !== job.source ? job.company : '', job.location].filter(Boolean);
    item.append(title, element('p', metadata.join(' · '), 'job-meta'));
    return item;
  });
  document.querySelector('#latest').replaceChildren(...(items.length ? items : [element('li', 'Tin mới sẽ xuất hiện tại đây.', 'empty')]));
}

function renderLog(log) {
  const signature = JSON.stringify(log);
  if (renderedLog === signature) return;
  renderedLog = signature;
  const items = log.slice().reverse().map(entry => {
    const time = element('time', clock.format(new Date(entry.time)));
    time.dateTime = entry.time;
    const meta = element('p', undefined, 'log-meta');
    meta.append(time, ` · ${sourceRows.get(entry.source)?.name || 'CSV'}`);
    const item = element('li');
    item.append(meta, element('p', entry.message, 'log-message'));
    return item;
  });
  document.querySelector('#log').replaceChildren(...(items.length ? items : [element('li', 'Nhật ký sẽ xuất hiện khi bắt đầu.', 'empty')]));
}

function render(data) {
  const run = data.run;
  active = run?.status === 'running';
  if (!active) stopping = false;
  renderSources(data.sources, run?.sources);
  updateControls();
  download.hidden = !run?.download_ready;
  setBadge(document.querySelector('#run-badge'), run?.status || 'idle');
  setText(document.querySelector('#jobs-count'), number.format(run?.jobs || 0));
  const jobTarget = document.querySelector('#job-target');
  jobTarget.hidden = !run?.target;
  if (run?.target) {
    setText(jobTarget, `${run.target_reached ? 'Đã đủ' : 'Mục tiêu'} ${number.format(run.target)} tin`);
  }
  setText(document.querySelector('#skills-count'), number.format(run?.with_skills || 0));
  setText(document.querySelector('#salary-count'), number.format(run?.with_salary || 0));
  const progress = Object.values(run?.sources || {});
  const completed = progress.filter(source => source.status === 'done').length;
  setText(document.querySelector('#source-count'), run ? `${completed}/${progress.length}` : '—');
  const time = run?.finished_at || run?.log.at(-1)?.time || run?.started_at;
  setText(document.querySelector('#updated'), time ? clock.format(new Date(time)) : 'Chờ cập nhật');
  renderLatest(run?.latest || []);
  renderLog(run?.log || []);
}

async function readState() {
  if (pending) return;
  try {
    const result = await fetch('/api/state', {cache: 'no-store'});
    if (!result.ok) throw new Error('Mất kết nối');
    const data = await result.json();
    if (pending) return;
    connected = true;
    render(data);
  } catch {
    connected = false;
    updateControls();
  }
  connection.dataset.state = connected ? 'ready' : 'error';
  const text = connected ? ' Đã kết nối' : ' Mất kết nối';
  if (connection.lastChild.textContent !== text) connection.lastChild.textContent = text;
}

async function command(route, body) {
  pending = true;
  formError.hidden = true;
  updateControls();
  try {
    const result = await fetch(route, {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
    });
    const response = await result.json();
    if (!result.ok) throw new Error(response.error);
    stopping = route.endsWith('/stop');
  } catch (error) {
    formError.textContent = error.message || 'Không gửi được lệnh.';
    formError.hidden = false;
  } finally {
    pending = false;
    await readState();
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  if (start.disabled) return;
  const data = new FormData(form);
  command('/api/start', {
    sources: checkedSources(), query: data.get('query'), city: data.get('city'),
    pages: Number(data.get('pages')), days: data.get('days') ? Number(data.get('days')) : null,
    target: data.get('target') ? Number(data.get('target')) : null,
  });
});
stop.addEventListener('click', () => command('/api/stop', {}));

window.addEventListener('hashchange', () => {
  const section = location.hash || '#overview';
  for (const link of document.querySelectorAll('.sidebar nav a')) {
    const current = link.hash === section;
    link.classList.toggle('current', current);
    if (current) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
});

async function poll() {
  if (!document.hidden) await readState();
  setTimeout(poll, 1000);
}
poll();
