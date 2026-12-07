/* 퍼스트90 간트차트 — 외부 라이브러리 없이 동작 */
(function () {
  'use strict';

  const LABEL_W = 260;
  const ROW_H = 38;
  const DAY = 86400000;
  const PX = { day: 30, week: 12, month: 4 };
  const PHASE_SPANS = [ // 입사일 기준 구간 (emp 막대 색 구분)
    ['week1', 1, 7], ['month1', 8, 30], ['settle', 31, 60], ['wrapup', 61, 90],
  ];

  const root = document.getElementById('gantt');
  if (!root) return;
  const tip = document.getElementById('ganttTip');
  const mode = root.dataset.mode;
  const csrf = document.querySelector('meta[name="csrf-token"]').content;
  const expanded = new Set();

  let data = null;
  let view = mode === 'employee' ? 'day' : 'week';
  try { view = localStorage.getItem('gantt.view.' + mode) || view; } catch (e) { /* 저장소 없음 */ }
  let firstRender = true;
  let dragging = null;

  // ---------- 날짜 도우미 (UTC 기준, 시간대 영향 없음) ----------
  const utc = (s) => { const [y, m, d] = s.split('-').map(Number); return Date.UTC(y, m - 1, d); };
  const iso = (t) => new Date(t).toISOString().slice(0, 10);
  const addDays = (s, n) => iso(utc(s) + n * DAY);
  const diff = (a, b) => Math.round((utc(a) - utc(b)) / DAY); // a - b (일)
  const dow = (s) => new Date(utc(s)).getUTCDay();
  const md = (s) => { const d = new Date(utc(s)); return (d.getUTCMonth() + 1) + '/' + d.getUTCDate(); };
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const withNext = (url) => url + (url.includes('?') ? '&' : '?') + 'next=' + encodeURIComponent(root.dataset.return);

  // ---------- 데이터 ----------
  async function load() {
    try {
      const res = await fetch(root.dataset.src, { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      if (res.status === 401) { location.href = '/login'; return; }
      if (!res.ok) throw new Error((await res.json()).error || res.statusText);
      data = await res.json();
      render();
    } catch (err) {
      root.innerHTML = '<div class="p-5 text-center text-danger">간트차트를 불러오지 못했습니다: ' + esc(err.message) + '</div>';
    }
  }

  function allTasks() {
    if (mode === 'employee') return data.tasks;
    return data.employees.flatMap((e) => e.tasks);
  }

  function buildRows() {
    const rows = [];
    if (mode === 'employee') {
      data.tasks.forEach((t) => rows.push({ type: 'task', task: t }));
    } else {
      data.employees.forEach((e) => {
        rows.push({ type: 'emp', emp: e });
        if (expanded.has(e.id)) e.tasks.forEach((t) => rows.push({ type: 'task', task: t, emp: e, child: true }));
      });
    }
    return rows;
  }

  function computeRange() {
    const starts = [data.today];
    const ends = [data.today];
    if (mode === 'employee') {
      starts.push(data.employee.hire_date);
      ends.push(data.milestones.d90);
    } else {
      data.employees.forEach((e) => { starts.push(e.hire_date); ends.push(e.d90); });
    }
    allTasks().forEach((t) => { starts.push(t.start); ends.push(t.end); });
    let start = addDays(starts.reduce((a, b) => (a < b ? a : b)), -3);
    let end = addDays(ends.reduce((a, b) => (a > b ? a : b)), 4);
    if (view === 'month') {
      start = start.slice(0, 8) + '01';
      const e = new Date(utc(end)); end = iso(Date.UTC(e.getUTCFullYear(), e.getUTCMonth() + 1, 0));
    } else if (view === 'week') {
      start = addDays(start, -((dow(start) + 6) % 7)); // 월요일로 맞춤
    }
    return { start, end, days: diff(end, start) + 1 };
  }

  // ---------- 렌더링 ----------
  function render() {
    const px = PX[view];
    document.querySelectorAll('[data-view]').forEach((b) => b.classList.toggle('active', b.dataset.view === view));

    if (mode === 'employee' && data.tasks.length === 0) {
      root.innerHTML = '<div class="p-5 text-center"><p class="text-body-secondary mb-3">등록된 업무가 없습니다 — 템플릿을 적용하거나 업무를 추가하세요.</p>' +
        '<a class="btn btn-primary me-2" href="' + esc(data.employee.detail_url) + '"><i class="bi bi-magic"></i> 템플릿 적용</a>' +
        '<a class="btn btn-outline-primary" href="' + esc(root.dataset.newTask) + '"><i class="bi bi-plus-lg"></i> 업무 추가</a></div>';
      return;
    }
    if (mode === 'all' && data.employees.length === 0) {
      root.innerHTML = '<div class="p-5 text-center text-body-secondary">입사 90일 이내 직원이 없습니다.</div>';
      return;
    }

    const range = computeRange();
    const rows = buildRows();
    const width = range.days * px;
    const x = (d) => diff(d, range.start) * px;
    const bodyH = rows.length * ROW_H;

    let html = '<div class="g-scroll"><div class="g-inner" style="width:' + (LABEL_W + width) + 'px">';
    html += renderHeader(range, px);
    html += '<div class="g-body" style="height:' + bodyH + 'px">';

    // 주말 음영 (일 보기)
    if (view === 'day') {
      for (let i = 0; i < range.days; i++) {
        const d = addDays(range.start, i);
        if (dow(d) === 0 || dow(d) === 6) html += '<div class="g-weekend" style="left:' + (LABEL_W + i * px) + 'px;width:' + px + 'px"></div>';
      }
    }

    rows.forEach((row, i) => { html += renderRow(row, i, x, px, width); });

    // 오늘 선, 30·60·90일 선
    if (mode === 'employee') {
      [['d30', '30일'], ['d60', '60일'], ['d90', '90일']].forEach(([k, label]) => {
        const left = LABEL_W + x(data.milestones[k]) + px;
        html += '<div class="g-line g-ms" style="left:' + left + 'px"><span>' + label + '</span></div>';
      });
    }
    html += '<div class="g-line g-today" style="left:' + (LABEL_W + x(data.today) + px / 2) + 'px"><span>오늘</span></div>';
    html += renderDeps(rows, x, px, width, bodyH);
    html += '</div></div></div>';
    const old = root.querySelector('.g-scroll');
    const keep = old ? { left: old.scrollLeft, top: old.scrollTop } : null;
    root.innerHTML = html;

    const sc = root.querySelector('.g-scroll');
    if (firstRender || !keep) {
      sc.scrollLeft = Math.max(0, x(data.today) - (sc.clientWidth - LABEL_W) / 3);
      firstRender = false;
    } else {
      sc.scrollLeft = keep.left;
      sc.scrollTop = keep.top;
    }
  }

  function renderHeader(range, px) {
    let top = '';
    let bottom = '';
    // 위 줄: 월(일/주 보기) 또는 연도(월 보기)
    let cur = range.start;
    while (cur <= range.end) {
      const d = new Date(utc(cur));
      let next;
      let label;
      if (view === 'month') {
        next = iso(Date.UTC(d.getUTCFullYear() + 1, 0, 1));
        label = d.getUTCFullYear() + '년';
      } else {
        next = iso(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1));
        label = d.getUTCFullYear() + '년 ' + (d.getUTCMonth() + 1) + '월';
      }
      const segEnd = next > range.end ? addDays(range.end, 1) : next;
      const left = diff(cur, range.start) * px;
      const w = diff(segEnd, cur) * px;
      top += '<div class="g-cell g-top" style="left:' + left + 'px;width:' + w + 'px">' + (w > 40 ? label : '') + '</div>';
      cur = next;
    }
    // 아래 줄: 일 / 주(월요일) / 월
    if (view === 'day') {
      for (let i = 0; i < range.days; i++) {
        const d = addDays(range.start, i);
        const cls = d === data.today ? ' is-today' : (dow(d) === 0 || dow(d) === 6 ? ' is-weekend' : '');
        bottom += '<div class="g-cell g-bottom' + cls + '" style="left:' + i * px + 'px;width:' + px + 'px">' + Number(d.slice(8)) + '</div>';
      }
    } else if (view === 'week') {
      for (let i = 0; i < range.days; i += 7) {
        bottom += '<div class="g-cell g-bottom" style="left:' + i * px + 'px;width:' + 7 * px + 'px">' + md(addDays(range.start, i)) + '</div>';
      }
    } else {
      let c = range.start;
      while (c <= range.end) {
        const d = new Date(utc(c));
        const next = iso(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1));
        const segEnd = next > range.end ? addDays(range.end, 1) : next;
        bottom += '<div class="g-cell g-bottom" style="left:' + diff(c, range.start) * px + 'px;width:' + diff(segEnd, c) * px + 'px">' + (d.getUTCMonth() + 1) + '월</div>';
        c = next;
      }
    }
    const corner = mode === 'employee' ? '업무' : '직원 / 업무';
    return '<div class="g-head"><div class="g-corner">' + corner + '</div>' +
      '<div class="g-scale" style="width:' + range.days * px + 'px"><div class="g-scale-row">' + top + '</div><div class="g-scale-row">' + bottom + '</div></div></div>';
  }

  function gridStyle(px, width) {
    const step = view === 'day' ? px : 7 * px;
    return 'width:' + width + 'px;background-size:' + step + 'px 100%';
  }

  function renderRow(row, i, x, px, width) {
    const top = i * ROW_H;
    if (row.type === 'emp') {
      const e = row.emp;
      const open = expanded.has(e.id);
      const left = x(e.hire_date);
      const w = (diff(e.d90, e.hire_date) + 1) * px;
      const segs = PHASE_SPANS.map(([cls, s, en]) => '<i class="seg phase-bg-' + cls + '" style="left:' + ((s - 1) / 90 * 100) + '%;width:' + ((en - s + 1) / 90 * 100) + '%"></i>').join('');
      return '<div class="g-row g-emp' + (open ? ' is-open' : '') + '" style="top:' + top + 'px">' +
        '<div class="g-label" data-toggle="' + e.id + '" title="' + esc(e.name) + ' 펼치기/접기">' +
          '<i class="bi ' + (open ? 'bi-caret-down-fill' : 'bi-caret-right-fill') + ' caret"></i>' +
          '<span class="g-name">' + esc(e.name) + '</span><span class="g-sub">' + esc(e.dept) + ' · ' + esc(e.day_label) + '</span>' +
          (e.attention ? '<i class="bi bi-exclamation-triangle-fill text-warning ms-1" title="관심 필요"></i>' : '') +
          '<a class="g-link" href="' + esc(e.gantt_url) + '" title="개인 간트차트"><i class="bi bi-box-arrow-up-right"></i></a>' +
        '</div>' +
        '<div class="g-track" style="' + gridStyle(px, width) + '">' +
          '<div class="g-bar g-emp-bar' + (e.attention ? ' is-attention' : '') + '" data-emp="' + e.id + '" style="left:' + left + 'px;width:' + Math.max(6, w - 2) + 'px">' +
            segs + '<b class="g-emp-prog" style="width:' + e.progress + '%"></b>' +
            '<span class="g-bar-label">' + esc(e.name) + ' · 진행 ' + e.progress + '%</span>' +
          '</div></div></div>';
    }
    const t = row.task;
    const left = x(t.start);
    const w = (diff(t.end, t.start) + 1) * px;
    const out = w < 110;
    const cls = 'g-bar g-task-bar phase-' + t.phase_class + (t.delayed ? ' is-late' : '') + (t.progress >= 100 ? ' is-done' : '') + (out ? ' label-out' : '');
    return '<div class="g-row g-task' + (row.child ? ' g-child' : '') + '" style="top:' + top + 'px">' +
      '<div class="g-label"><a href="' + esc(withNext(t.edit_url)) + '" title="' + esc(t.name) + '">' +
        '<span class="g-name">' + esc(t.name) + '</span></a><span class="g-sub">' + esc(t.owner) + '</span></div>' +
      '<div class="g-track" style="' + gridStyle(px, width) + '">' +
        '<div class="' + cls + '" data-task="' + t.id + '" style="left:' + left + 'px;width:' + Math.max(6, w - 2) + 'px">' +
          '<b class="g-prog" style="width:' + t.progress + '%"></b>' +
          '<span class="g-bar-label">' + esc(t.name) + '</span>' +
          '<span class="g-handle" title="끌어서 기간 변경"></span>' +
        '</div></div></div>';
  }

  function renderDeps(rows, x, px, width, bodyH) {
    const index = new Map();
    rows.forEach((r, i) => { if (r.type === 'task') index.set(r.task.id, { i, t: r.task }); });
    let paths = '';
    rows.forEach((r, i) => {
      if (r.type !== 'task') return;
      (r.task.dependencies || []).forEach((depId) => {
        const dep = index.get(depId);
        if (!dep) return;
        const x1 = LABEL_W + x(dep.t.end) + px - 2;
        const y1 = dep.i * ROW_H + ROW_H / 2;
        const x2 = LABEL_W + x(r.task.start);
        const y2 = i * ROW_H + ROW_H / 2;
        const mid = y1 < y2 ? (dep.i + 1) * ROW_H : dep.i * ROW_H;
        paths += '<path d="M' + x1 + ' ' + y1 + ' h8 V' + mid + ' H' + (x2 - 10) + ' V' + y2 + ' H' + (x2 - 1) + '" />';
      });
    });
    if (!paths) return '';
    return '<svg class="g-deps" width="' + (LABEL_W + width) + '" height="' + bodyH + '">' +
      '<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 L8 4 L0 8 z"/></marker></defs>' +
      '<g marker-end="url(#arrow)">' + paths.replace(/<path /g, '<path marker-end="url(#arrow)" ') + '</g></svg>';
  }

  // ---------- 찾기 ----------
  function findTask(id) { return allTasks().find((t) => t.id === id); }
  function findEmp(id) { return mode === 'all' ? data.employees.find((e) => e.id === id) : null; }

  // ---------- 툴팁 ----------
  function showTip(ev, html) {
    tip.innerHTML = html;
    tip.hidden = false;
    moveTip(ev);
  }
  function moveTip(ev) {
    const pad = 14;
    let left = ev.clientX + pad;
    let top = ev.clientY + pad;
    const r = tip.getBoundingClientRect();
    if (left + r.width > window.innerWidth - 8) left = ev.clientX - r.width - pad;
    if (top + r.height > window.innerHeight - 8) top = ev.clientY - r.height - pad;
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  }
  function taskTip(t, start, end) {
    const s = start || t.start;
    const e = end || t.end;
    return '<div class="fw-semibold mb-1">' + esc(t.name) + '</div>' +
      '<div>구간 <b>' + esc(t.phase) + '</b> · 담당 <b>' + esc(t.owner) + '</b></div>' +
      '<div>기간 ' + s + ' ~ ' + e + ' (' + (diff(e, s) + 1) + '일)</div>' +
      '<div>진행률 ' + t.progress + '% · 상태 <b class="' + (t.delayed ? 'text-danger' : '') + '">' + esc(t.status) + '</b></div>';
  }
  function empTip(e) {
    return '<div class="fw-semibold mb-1">' + esc(e.name) + ' <span class="fw-normal">' + esc(e.position) + '</span></div>' +
      '<div>' + esc(e.dept) + ' · ' + esc(e.day_label) + ' · ' + esc(e.phase) + '</div>' +
      '<div>입사 ' + e.hire_date + ' → 90일 ' + e.d90 + '</div>' +
      '<div>진행률 ' + e.progress + '% (경과 기준 ' + e.expected + '%)' + (e.attention ? ' · <b class="text-warning">관심 필요</b>' : '') + '</div>' +
      '<div class="text-body-secondary mt-1">클릭하면 업무가 펼쳐집니다</div>';
  }

  root.addEventListener('mouseover', (ev) => {
    if (dragging) return;
    const bar = ev.target.closest('.g-bar');
    if (!bar) return;
    if (bar.dataset.task) showTip(ev, taskTip(findTask(Number(bar.dataset.task))));
    else if (bar.dataset.emp) showTip(ev, empTip(findEmp(Number(bar.dataset.emp))));
  });
  root.addEventListener('mousemove', (ev) => { if (!tip.hidden) moveTip(ev); });
  root.addEventListener('mouseout', (ev) => {
    const bar = ev.target.closest('.g-bar');
    if (bar && !bar.contains(ev.relatedTarget)) tip.hidden = true;
  });

  // ---------- 펼치기 / 접기 ----------
  root.addEventListener('click', (ev) => {
    if (ev.target.closest('.g-link')) return;
    const toggle = ev.target.closest('[data-toggle]') || ev.target.closest('.g-emp-bar');
    if (!toggle) return;
    const id = Number(toggle.dataset.toggle || toggle.dataset.emp);
    if (expanded.has(id)) expanded.delete(id); else expanded.add(id);
    tip.hidden = true;
    render();
  });

  // ---------- 드래그: 이동 / 기간 변경 ----------
  root.addEventListener('pointerdown', (ev) => {
    const bar = ev.target.closest('.g-task-bar');
    if (!bar || ev.button !== 0) return;
    const t = findTask(Number(bar.dataset.task));
    dragging = {
      bar, t,
      kind: ev.target.classList.contains('g-handle') ? 'resize' : 'move',
      x0: ev.clientX,
      left0: parseFloat(bar.style.left),
      width0: parseFloat(bar.style.width),
      moved: false,
      delta: 0,
    };
    bar.setPointerCapture(ev.pointerId);
    ev.preventDefault();
  });

  root.addEventListener('pointermove', (ev) => {
    if (!dragging) return;
    const px = PX[view];
    const dx = ev.clientX - dragging.x0;
    if (Math.abs(dx) > 3) dragging.moved = true;
    if (!dragging.moved) return;
    let delta = Math.round(dx / px);
    const span = diff(dragging.t.end, dragging.t.start);
    if (dragging.kind === 'resize') {
      delta = Math.max(delta, -span); // 종료일 >= 시작일
      dragging.bar.style.width = Math.max(6, dragging.width0 + delta * px) + 'px';
    } else {
      dragging.bar.style.left = (dragging.left0 + delta * px) + 'px';
    }
    dragging.delta = delta;
    dragging.bar.classList.add('is-dragging');
    const s = dragging.kind === 'move' ? addDays(dragging.t.start, delta) : dragging.t.start;
    const e = addDays(dragging.t.end, delta);
    showTip(ev, taskTip(dragging.t, s, e));
  });

  root.addEventListener('pointerup', async () => {
    if (!dragging) return;
    const d = dragging;
    dragging = null;
    tip.hidden = true;
    if (!d.moved) { // 단순 클릭 → 수정 화면
      location.href = withNext(d.t.edit_url);
      return;
    }
    if (d.delta === 0) { render(); return; }
    const body = d.kind === 'move'
      ? { start: addDays(d.t.start, d.delta), end: addDays(d.t.end, d.delta) }
      : { end: addDays(d.t.end, d.delta) };
    try {
      const res = await fetch('/api/tasks/' + d.t.id, {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
        body: JSON.stringify(body),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.error || '저장 실패');
      Object.assign(d.t, json.task);
      if (mode === 'all') {
        const emp = data.employees.find((e) => e.tasks.includes(d.t));
        if (emp) emp.progress = json.employee_progress;
      }
    } catch (err) {
      alert('일정을 저장하지 못했습니다: ' + err.message);
    }
    render();
  });

  // ---------- 툴바 ----------
  document.querySelectorAll('[data-view]').forEach((btn) => btn.addEventListener('click', () => {
    view = btn.dataset.view;
    try { localStorage.setItem('gantt.view.' + mode, view); } catch (e) { /* 무시 */ }
    firstRender = true;
    render();
  }));
  const ea = document.getElementById('expandAll');
  const ca = document.getElementById('collapseAll');
  if (ea) ea.addEventListener('click', () => { data.employees.forEach((e) => expanded.add(e.id)); render(); });
  if (ca) ca.addEventListener('click', () => { expanded.clear(); render(); });

  load();
})();
