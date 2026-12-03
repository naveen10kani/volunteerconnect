(() => {
  /* ================= helpers ================= */
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const csrf = () => $('meta[name=csrf-token]').content;
  const root = document.documentElement;
  const reduce = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };
  const isTyping = t => !!t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);

  /* ================= theme + menu ================= */
  function toggleTheme() {
    const t = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = t; store.set('vc-theme', t);
    toast(`${t === 'dark' ? 'Dark' : 'Light'} mode on`, 'info', 1800);
  }
  $('#theme-btn')?.addEventListener('click', toggleTheme);
  $('#menu-btn')?.addEventListener('click', e => {
    const n = $('#nav'); n.classList.toggle('open');
    e.currentTarget.setAttribute('aria-expanded', n.classList.contains('open'));
  });
  $$('[data-fill]').forEach(b => b.addEventListener('click', () => {
    const u = $('#id_username'); u.value = b.dataset.fill; u.focus();
    toast(`Username filled — type the demo password`, 'info', 2600);
  }));

  /* ================= toasts ================= */
  const toasts = $('#toasts');
  function toast(msg, kind = 'success', life = 4400) {
    if (!toasts) return;
    const t = document.createElement('div');
    t.className = 'toast ' + kind;
    t.innerHTML = '<span></span><i class="tbar"></i>';
    t.firstChild.textContent = msg;
    toasts.appendChild(t);
    setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 350); }, life);
  }
  $$('.toast[data-seed]').forEach(t => {
    const b = document.createElement('i'); b.className = 'tbar'; t.appendChild(b);
    setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 350); }, 4500);
  });

  /* ================= seat pips ================= */
  function drawPips(scope = document) {
    $$('.pips[data-cap]', scope).forEach(el => {
      const cap = +el.dataset.cap, filled = +el.dataset.filled, shown = Math.min(cap, 30);
      const prev = +(el.dataset.prev || -1);
      el.innerHTML = '';
      for (let i = 0; i < shown; i++) {
        const p = document.createElement('i');
        if (i < filled) p.className = 'on' + (prev >= 0 && i >= prev ? ' pop' : '');
        el.appendChild(p);
      }
      if (cap > shown) { const m = document.createElement('small'); m.className = 'muted'; m.textContent = `+${cap - shown}`; el.appendChild(m); }
      el.dataset.prev = filled;
    });
  }

  /* ================= confetti ================= */
  function confetti() {
    if (reduce()) return;
    const c = $('#confetti'), x = c.getContext('2d'); c.width = innerWidth; c.height = innerHeight;
    const cols = ['#7c6cff', '#37d9ad', '#ffc24b', '#ff6b81'];
    const ps = Array.from({ length: 90 }, () => ({ x: innerWidth / 2, y: innerHeight * .6, vx: (Math.random() - .5) * 15, vy: -Math.random() * 15 - 4, s: 4 + Math.random() * 5, c: cols[(Math.random() * 4) | 0], r: Math.random() * 6 }));
    let f = 0;
    (function tick() {
      x.clearRect(0, 0, c.width, c.height);
      ps.forEach(p => { p.vy += .45; p.x += p.vx; p.y += p.vy; p.r += .2; x.save(); x.translate(p.x, p.y); x.rotate(p.r); x.fillStyle = p.c; x.fillRect(-p.s / 2, -p.s / 2, p.s, p.s * .6); x.restore(); });
      if (++f < 95) requestAnimationFrame(tick); else x.clearRect(0, 0, c.width, c.height);
    })();
  }

  /* ================= animated metrics (counts, bars, rings) ================= */
  function roll(el, from, to, suffix) {
    if (reduce() || from === to) { el.textContent = to + suffix; return; }
    const dur = 750, t0 = performance.now();
    const step = now => {
      const p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(from + (to - from) * e) + suffix;
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  function snapshot(scope) {
    return {
      counts: $$('[data-count]', scope).map(el => parseInt(el.textContent, 10) || 0),
      bars: $$('.bar > i', scope).map(el => el.style.width || '0%'),
      rings: $$('[data-ring]', scope).map(el => parseFloat(el.style.getPropertyValue('--pct')) || 0)
    };
  }
  function metrics(scope, prev) {
    $$('[data-count]', scope).forEach((el, i) => {
      const to = +el.dataset.count; if (!isFinite(to)) return;
      const suffix = el.dataset.suffix || '';
      const from = prev && prev.counts[i] !== undefined ? prev.counts[i] : 0;
      roll(el, from, to, suffix);
    });
    $$('.bar > i', scope).forEach((el, i) => {
      const target = el.style.width || '0%';
      const from = prev && prev.bars[i] !== undefined ? prev.bars[i] : '0%';
      if (prev && from === target) return;
      el.style.width = from;
      void el.offsetWidth;                 /* reflow so the transition runs */
      el.style.width = target;
    });
    $$('[data-ring]', scope).forEach((el, i) => {
      const target = parseFloat(el.style.getPropertyValue('--pct')) || 0;
      const from = prev && prev.rings[i] !== undefined ? prev.rings[i] : 0;
      if (prev && from === target) return;
      el.style.setProperty('--pct', from);
      void el.offsetWidth;
      requestAnimationFrame(() => el.style.setProperty('--pct', target));
    });
  }

  /* ================= reveal on scroll ================= */
  function reveal(scope = document) {
    const els = $$('[data-reveal]:not(.in)', scope);
    if (!els.length) return;
    if (reduce() || !('IntersectionObserver' in window)) { els.forEach(e => e.classList.add('in')); return; }
    const io = new IntersectionObserver(entries => {
      entries.forEach(en => { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } });
    }, { rootMargin: '0px 0px -6% 0px', threshold: .06 });
    els.forEach((e, i) => { e.style.setProperty('--i', i); io.observe(e); });
  }

  /* ================= live region ================= */
  const live = $('#live'), pill = $('#live-pill'), liveText = $('#live-text');
  let version = +(pill?.dataset.version || 0), fails = 0, lastOk = new Date(), timer;
  const clock = d => d.toLocaleTimeString([], { hour12: false });
  function setState(s) {
    if (!pill) return;
    pill.dataset.state = s;
    liveText.textContent = (s === 'live' ? 'Live · ' : 'Stale · ') + clock(lastOk);
    const b = $('#stale-banner'); if (b) { b.hidden = s === 'live'; $('#stale-time').textContent = clock(lastOk); }
  }

  function partialUrl() {
    const base = live.dataset.partialUrl;
    if (live.dataset.useFilters) { const q = location.search; return base + q; }
    return base;
  }

  async function refreshLive(opts = {}) {
    if (!live) return;
    const { flash = true, announce = false, animate = true } = opts;
    const r = await fetch(partialUrl(), { headers: { 'X-Requested-With': 'fetch' }, credentials: 'same-origin' });
    if (!r.ok) throw new Error('bad status ' + r.status);
    const html = await r.text();
    const old = {}; $$('[data-flip]', live).forEach(e => old[e.dataset.flip] = e.textContent.trim());
    const prevPips = {}; $$('.pips', live).forEach((e, i) => prevPips[i] = e.dataset.prev);
    const prevMetrics = snapshot(live);

    live.innerHTML = html;

    $$('.pips', live).forEach((e, i) => { if (prevPips[i] !== undefined) e.dataset.prev = prevPips[i]; });
    drawPips(live);
    metrics(live, prevMetrics);

    let flipped = 0;
    if (flash) $$('[data-flip]', live).forEach(e => {
      if (old[e.dataset.flip] !== undefined && old[e.dataset.flip] !== e.textContent.trim()) { e.classList.add('flip'); flipped++; }
    });
    live.classList.add('swap'); setTimeout(() => live.classList.remove('swap'), 400);
    afterSwap(animate);
    if (announce && flipped) toast(`Seats changed live — ${flipped} number${flipped > 1 ? 's' : ''} updated`, 'info', 3200);
  }

  async function poll() {
    try {
      const r = await fetch('/api/pulse/', { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } });
      if (r.status === 401) { location.href = '/login/'; return; }
      if (!r.ok) throw new Error('pulse ' + r.status);
      const d = await r.json();
      const badge = $('#unread-badge');
      if (badge) {
        const prev = +badge.textContent || 0;
        badge.textContent = d.unread; badge.hidden = !d.unread;
        if (d.unread > prev) { badge.classList.remove('pulse'); void badge.offsetWidth; badge.classList.add('pulse'); }
      }
      if (d.version !== version) {
        version = d.version;
        await refreshLive({ flash: true, announce: true });
      }
      fails = 0; lastOk = new Date(); setState('live');
    } catch (e) { fails++; if (fails >= 2) setState('stale'); }
    timer = setTimeout(poll, document.hidden ? 12000 : (fails ? 6000 : 3000));
  }

  /* ================= shift board: sort + view + count ================= */
  const sortSel = $('#sort');
  function applySort() {
    const box = $('#live.cards'); if (!box || !sortSel || sortSel.value === 'server') return;
    const mode = sortSel.value;
    const kids = $$('.shift', box);
    kids.sort((a, b) => {
      if (mode === 'seats') return (+b.dataset.vacant - +a.dataset.vacant) || (a.dataset.start < b.dataset.start ? -1 : 1);
      if (mode === 'title') return a.dataset.title.localeCompare(b.dataset.title);
      return a.dataset.start < b.dataset.start ? -1 : a.dataset.start > b.dataset.start ? 1 : 0;
    });
    const empty = $('.empty', box);
    kids.forEach(k => box.insertBefore(k, empty || null));
  }
  function applyView() {
    const box = $('#live.cards'); if (!box) return;
    const v = store.get('vc-view', 'list');
    box.classList.toggle('gview', v === 'grid');
    $$('[data-view]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === v)));
  }
  function updateCount() {
    const el = $('#result-count'), box = $('#live.cards'); if (!el || !box) return;
    const n = $$('.shift', box).length;
    el.innerHTML = `<i></i>${n} shift${n === 1 ? '' : 's'} shown`;
  }
  function afterSwap(animate = true) { applySort(); applyView(); updateCount(); if (animate) animateIn(live); }

  document.addEventListener('click', e => {
    if (!(e.target instanceof Element)) return;
    const v = e.target.closest('[data-view]'); if (!v) return;
    store.set('vc-view', v.dataset.view); applyView();
    toast(`${v.dataset.view === 'grid' ? 'Grid' : 'List'} view`, 'info', 1500);
  });
  sortSel?.addEventListener('change', applySort);

  /* ================= filters (server-side, debounced) ================= */
  const filters = $('#filters');
  if (filters && live) {
    let t;
    const apply = () => {
      const p = new URLSearchParams(new FormData(filters));
      [...p].forEach(([k, v]) => { if (!v) p.delete(k); });
      history.replaceState(null, '', p.toString() ? '?' + p : location.pathname);
      refreshLive({ flash: false, animate: true }).catch(() => setState('stale'));
    };
    filters.addEventListener('input', e => { if (e.target.tagName === 'SELECT' || e.target.type === 'date') apply(); else { clearTimeout(t); t = setTimeout(apply, 260); } });
    filters.addEventListener('submit', e => { e.preventDefault(); apply(); });
  }

  /* ================= AJAX actions ================= */
  document.addEventListener('submit', async e => {
    const f = e.target.closest('form[data-action]'); if (!f) return;
    e.preventDefault();
    const btn = f.querySelector('button[type=submit]');
    const label = btn ? btn.innerHTML : '';
    if (btn) { btn.disabled = true; btn.textContent = '…'; }
    try {
      const r = await fetch(f.action, { method: 'POST', body: new FormData(f), credentials: 'same-origin',
        headers: { 'X-Requested-With': 'fetch', 'X-CSRFToken': csrf() } });
      let d; try { d = await r.json(); } catch (_) { throw new Error('Server error'); }
      toast(d.message, d.ok ? (d.code === 'waitlisted' ? 'warning' : 'success') : 'error');
      if (d.ok && d.code === 'confirmed') confetti();
      await refreshLive({ flash: true, announce: false, animate: false });
      version = d.version || version;
      setState('live');
    } catch (err) {
      toast('Could not reach the server — your action was not saved. Try again.', 'error');
      setState('stale');
    } finally { if (btn) { btn.disabled = false; btn.innerHTML = label; } }
  });

  /* ================= scroll progress ================= */
  const sbar = $('#scroll-bar');
  const onScroll = () => {
    if (!sbar) return;
    const h = document.documentElement, max = h.scrollHeight - h.clientHeight;
    sbar.style.width = (max > 0 ? (h.scrollTop / max) * 100 : 0) + '%';
  };
  addEventListener('scroll', onScroll, { passive: true });
  addEventListener('resize', onScroll);

  /* ================= overlays: command menu + shortcuts ================= */
  const cmdk = $('#cmdk'), cmdkInput = $('#cmdk-input'), cmdkList = $('#cmdk-list'), help = $('#shortcuts');
  let items = [], sel = 0;

  const staff = document.body.dataset.staff === '1';
  const authed = document.body.dataset.auth === '1';
  const url = p => location.pathname.startsWith(p) && p !== '/';

  function commands(q = '') {
    const base = [
      ...(authed ? [
        { t: 'Go to dashboard', g: 'Pages', i: 'i-home', k: 'g d', run: () => go('/') },
        { t: 'Browse shift board', g: 'Pages', i: 'i-list', k: 'g s', run: () => go('/shifts/') },
        { t: 'My roles & approvals', g: 'Pages', i: 'i-badge', k: 'g r', run: () => go('/roles/') },
        { t: 'Schedule updates', g: 'Pages', i: 'i-bell', k: 'g u', run: () => go('/updates/') },
        ...(staff ? [
          { t: 'Events', g: 'Pages', i: 'i-cal', k: 'g e', run: () => go('/events/') },
          { t: 'Audit log', g: 'Pages', i: 'i-shield', k: 'g a', run: () => go('/audit/') },
          { t: 'Create a new shift', g: 'Create', i: 'i-plus', run: () => go('/shifts/new/') },
          { t: 'Create a new event', g: 'Create', i: 'i-plus', run: () => go('/events/new/') }
        ] : []),
        { t: 'Toggle light / dark theme', g: 'Actions', i: 'i-bolt', k: 't', run: toggleTheme },
        { t: 'Show keyboard shortcuts', g: 'Actions', i: 'i-bolt', k: '?', run: () => openModal(help) },
        { t: 'Sign out', g: 'Actions', i: 'i-arrow', run: signOut }
      ] : [
        { t: 'Sign in', g: 'Account', i: 'i-arrow', run: () => go('/login/') },
        { t: 'Create a volunteer account', g: 'Account', i: 'i-plus', run: () => go('/register/') },
        { t: 'Toggle light / dark theme', g: 'Actions', i: 'i-bolt', k: 't', run: toggleTheme },
        { t: 'Show keyboard shortcuts', g: 'Actions', i: 'i-bolt', k: '?', run: () => openModal(help) }
      ])
    ];
    if (q) base.unshift({ t: `Search the shift board for “${q}”`, g: 'Search', i: 'i-search', run: () => go('/shifts/?q=' + encodeURIComponent(q)) });
    const needle = q.toLowerCase();
    return needle ? base.filter(c => (c.t + ' ' + c.g).toLowerCase().includes(needle)) : base;
  }
  const go = p => { location.href = p; };
  function signOut() {
    const f = document.createElement('form');
    f.method = 'post'; f.action = '/logout/';
    const i = document.createElement('input'); i.type = 'hidden'; i.name = 'csrfmiddlewaretoken'; i.value = csrf();
    f.appendChild(i); document.body.appendChild(f); f.submit();
  }

  function renderCmdk(q = '') {
    items = commands(q); sel = 0;
    if (!items.length) { cmdkList.innerHTML = '<li class="cmdk-empty">No matches — press Enter to search the board anyway</li>'; return; }
    cmdkList.innerHTML = items.map((c, i) =>
      `<li role="option" aria-selected="${i === 0}"><svg class="ico sm" aria-hidden="true"><use href="#${c.i || 'i-bolt'}"/></svg><span>${c.t}</span><span class="g">${c.g}</span>${c.k ? `<span class="kbd-hint">${c.k}</span>` : ''}</li>`
    ).join('');
  }
  function move(d) {
    if (!items.length) return;
    sel = (sel + d + items.length) % items.length;
    $$('li', cmdkList).forEach((li, i) => li.setAttribute('aria-selected', String(i === sel)));
    const el = cmdkList.children[sel]; if (el) el.scrollIntoView({ block: 'nearest' });
  }
  function openCmdk() { if (!cmdk) return; cmdk.hidden = false; cmdkInput.value = ''; renderCmdk(''); setTimeout(() => cmdkInput.focus(), 30); }
  function closeCmdk() { cmdk.hidden = true; }
  function openModal(m) { if (m) { m.hidden = false; const b = $('.modal-close', m); b && b.focus(); } }
  function closeModal(m) { if (m) m.hidden = true; }
  function closeOverlays() { closeCmdk(); $$('.modal').forEach(closeModal); }

  cmdkInput?.addEventListener('input', () => renderCmdk(cmdkInput.value.trim()));
  cmdkList?.addEventListener('mousedown', e => {
    const li = e.target.closest('li'); if (!li) return;
    const i = $$('li', cmdkList).indexOf(li);
    if (items[i]) { e.preventDefault(); closeCmdk(); items[i].run(); }
  });
  cmdkInput?.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { e.preventDefault(); move(1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
    else if (e.key === 'Enter') { e.preventDefault(); const c = items[sel]; if (c) { closeCmdk(); c.run(); } else if (cmdkInput.value) { const q = cmdkInput.value; closeCmdk(); go('/shifts/?q=' + encodeURIComponent(q)); } }
  });
  $('.cmdk-back')?.addEventListener('click', closeCmdk);
  document.addEventListener('click', e => {
    if (!(e.target instanceof Element)) return;
    if (e.target.closest('[data-open-cmdk]')) openCmdk();
    else if (e.target.closest('[data-open-shortcuts]')) openModal(help);
  });
  document.addEventListener('click', e => {
    const c = e.target.closest('[data-close-modal]');
    if (c) closeModal(c.closest('.modal'));
  });
  $$('.modal').forEach(m => m.addEventListener('click', e => { if (e.target === m) closeModal(m); }));

  /* ================= keyboard shortcuts ================= */
  let seq = '', seqT;
  addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); cmdk && (cmdk.hidden ? openCmdk() : closeCmdk()); return; }
    if (e.key === 'Escape') { closeOverlays(); if (isTyping(e.target)) e.target.blur(); return; }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (isTyping(e.target)) return;

    if (e.key === '?') { e.preventDefault(); openModal(help); return; }
    if (e.key === '/') { const s = $('#filters input[type=search]'); if (s) { e.preventDefault(); s.focus(); } return; }
    if (e.key === 't') { toggleTheme(); return; }
    if (e.key === 'g') { seq = 'g'; clearTimeout(seqT); seqT = setTimeout(() => seq = '', 1300); return; }
    if (seq === 'g') {
      seq = '';
      const map = { d: '/', s: '/shifts/', r: '/roles/', u: '/updates/', e: '/events/', a: '/audit/' };
      const p = map[e.key.toLowerCase()];
      if (p && (staff || !['/events/', '/audit/'].includes(p))) { e.preventDefault(); go(p); }
    }
  });

  /* ==========================================================================
   MOTION DESIGN — intro splash, stagger, tilt, magnetic buttons, transitions
   ========================================================================== */
const noMotion = () => reduce();

/* ---- intro splash: once per browser tab ---- */
(function splash() {
  if (noMotion()) return;
  let seen = null;
  try { seen = sessionStorage.getItem('vc-splash'); sessionStorage.setItem('vc-splash', '1'); } catch (e) {}
  if (seen) return;
  const s = document.createElement('div');
  s.className = 'splash'; s.setAttribute('aria-hidden', 'true');
  s.innerHTML = '<div class="splash-in"><span class="brand-mark"></span><b>VolunteerConnect</b><small>live shift planner</small><i></i></div>';
  document.body.appendChild(s);
  setTimeout(() => s.classList.add('gone'), 1000);
  setTimeout(() => s.remove(), 1700);
})();

/* ---- staggered entrance for cards, stats, panels, timeline items ---- */
function animateIn(scope = document) {
  if (noMotion() || !scope) return;
  const plan = ['.stat', '.shift', '.panel', '.tl', '.feature'];
  const used = new Set();
  plan.forEach(sel => $$(sel, scope).forEach(el => {
    if (used.has(el)) return; used.add(el);
    const sibs = [...(el.parentElement ? el.parentElement.children : [])];
    const i = Math.max(0, sibs.indexOf(el));
    el.style.setProperty('--i', Math.min(i, 8));
    el.classList.remove('enter'); void el.offsetWidth; el.classList.add('enter');
    el.addEventListener('animationend', () => { el.classList.remove('enter'); el.style.removeProperty('--i'); }, { once: true });
  }));
}

/* ---- 3D tilt + glare on shift cards (pointer devices only) ---- */
const fine = matchMedia('(hover:hover) and (pointer:fine)').matches;
if (fine) {
  let raf = null, target = null, rect = null;
  document.addEventListener('pointermove', e => {
    const card = e.target.closest ? e.target.closest('.shift') : null;
    if (card !== target) { target = card; rect = card ? card.getBoundingClientRect() : null; }
    if (!target || !rect || target.classList.contains('enter')) return;
    const x = (e.clientX - rect.left) / rect.width, y = (e.clientY - rect.top) / rect.height;
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = null;
      target.style.setProperty('--gx', (x * 100).toFixed(1) + '%');
      target.style.setProperty('--gy', (y * 100).toFixed(1) + '%');
      target.style.transform =
        `perspective(900px) rotateX(${((0.5 - y) * 5).toFixed(2)}deg) rotateY(${((x - 0.5) * 6).toFixed(2)}deg) translateY(-5px)`;
    });
  }, { passive: true });
  document.addEventListener('pointerout', e => {
    const card = e.target.closest ? e.target.closest('.shift') : null;
    if (card && !card.contains(e.relatedTarget)) { card.style.transform = ''; card.style.removeProperty('--gx'); card.style.removeProperty('--gy'); }
  });
}

/* ---- magnetic pull on primary buttons ---- */
if (fine) {
  const mag = e => {
    const b = e.target.closest ? e.target.closest('.btn') : null;
    if (!b) return;
    const r = b.getBoundingClientRect();
    b.style.setProperty('--mx', (((e.clientX - r.left) / r.width - .5) * 8).toFixed(1) + 'px');
    b.style.setProperty('--my', (((e.clientY - r.top) / r.height - .5) * 5).toFixed(1) + 'px');
  };
  document.addEventListener('pointermove', mag, { passive: true });
  document.addEventListener('pointerout', e => {
    const b = e.target.closest ? e.target.closest('.btn') : null;
    if (b && !b.contains(e.relatedTarget)) { b.style.setProperty('--mx', '0px'); b.style.setProperty('--my', '0px'); }
  });
}

/* ---- cursor spotlight over the auth hero ---- */
const auth = $('.auth');
if (auth && fine) {
  const spot = document.createElement('span');
  spot.className = 'spot'; spot.setAttribute('aria-hidden', 'true');
  auth.insertBefore(spot, auth.firstChild);
  auth.addEventListener('pointermove', e => {
    const r = auth.getBoundingClientRect();
    spot.style.setProperty('--mx', (e.clientX - r.left) + 'px');
    spot.style.setProperty('--my', (e.clientY - r.top) + 'px');
  }, { passive: true });
}

/* ---- compact header once you scroll ---- */
const header = $('.top');
addEventListener('scroll', () => {
  if (!header) return;
  header.classList.toggle('scrolled', scrollY > 10);
}, { passive: true });

/* ---- page transitions: fade out, navigate, the new page rises in ---- */
document.addEventListener('click', e => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = e.target.closest ? e.target.closest('a[href]') : null;
  if (!a || a.target === '_blank' || a.hasAttribute('download') || a.hasAttribute('data-no-transition')) return;
  const url = new URL(a.href, location.href);
  if (url.origin !== location.origin || url.protocol.slice(0, 4) !== 'http') return;
  if (url.pathname === location.pathname && url.search === location.search) return;
  e.preventDefault();
  if (noMotion()) { location.href = url.href; return; }
  document.documentElement.classList.add('page-out');
  setTimeout(() => { location.href = url.href; }, 170);
});

/* ---- ambient particle field (aurora background) ---- */
(function particles() {
  const c = document.getElementById('fx');
  if (!c || noMotion()) { if (c) c.remove(); return; }
  const ctx = c.getContext('2d');
  const palette = ['124,108,255', '55,217,173', '255,194,75', '168,155,255'];
  let w = 0, h = 0, parts = [], run = true, mx = 0, my = 0, tx = 0, ty = 0, pt = 0;

  function size() {
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    w = innerWidth; h = innerHeight;
    c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    c.style.width = w + 'px'; c.style.height = h + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = w < 700 ? 30 : w < 1200 ? 48 : 64;
    parts = Array.from({ length: n }, () => ({
      x: Math.random() * w, y: Math.random() * h,
      vx: (Math.random() - .5) * .26, vy: (Math.random() - .5) * .26,
      r: Math.random() * 1.7 + .5,
      c: palette[(Math.random() * palette.length) | 0],
      a: Math.random() * .45 + .22,
      z: Math.random() * .8 + .25
    }));
  }

  function loop() {
    if (!run) return;
    ctx.clearRect(0, 0, w, h);
    mx += (tx - mx) * .045; my += (ty - my) * .045;
    for (const p of parts) {
      p.x += p.vx; p.y += p.vy;
      if (p.x < -30) p.x = w + 30; else if (p.x > w + 30) p.x = -30;
      if (p.y < -30) p.y = h + 30; else if (p.y > h + 30) p.y = -30;
    }
    /* links */
    ctx.lineWidth = 1;
    for (let i = 0; i < parts.length; i++) {
      const a = parts[i], ax = a.x + mx * a.z, ay = a.y + my * a.z;
      for (let j = i + 1; j < parts.length; j++) {
        const b = parts[j], bx = b.x + mx * b.z, by = b.y + my * b.z;
        const dx = ax - bx, dy = ay - by, d2 = dx * dx + dy * dy;
        if (d2 > 16900) continue;
        ctx.strokeStyle = 'rgba(' + a.c + ',' + ((1 - Math.sqrt(d2) / 130) * .13).toFixed(3) + ')';
        ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke();
      }
    }
    /* dots + glow */
    for (const p of parts) {
      const x = p.x + mx * p.z, y = p.y + my * p.z;
      ctx.fillStyle = 'rgba(' + p.c + ',' + (p.a * .16).toFixed(3) + ')';
      ctx.beginPath(); ctx.arc(x, y, p.r * 4, 0, 6.2832); ctx.fill();
      ctx.fillStyle = 'rgba(' + p.c + ',' + p.a.toFixed(3) + ')';
      ctx.beginPath(); ctx.arc(x, y, p.r, 0, 6.2832); ctx.fill();
    }
    requestAnimationFrame(loop);
  }

  size();
  addEventListener('resize', () => { clearTimeout(pt); pt = setTimeout(size, 200); }, { passive: true });
  addEventListener('pointermove', e => {
    tx = (e.clientX / innerWidth - .5) * 34;
    ty = (e.clientY / innerHeight - .5) * 34;
  }, { passive: true });
  document.addEventListener('visibilitychange', () => {
    run = !document.hidden;
    if (run) requestAnimationFrame(loop);
  });
  requestAnimationFrame(loop);
})();

/* ================= boot ================= */
  metrics(document, null);
  drawPips();
  reveal();
  animateIn(document);
  applyView(); applySort(); updateCount();
  onScroll();
  if (pill) { setState('live'); timer = setTimeout(poll, 2500); }
  document.addEventListener('visibilitychange', () => { if (!document.hidden && pill) { clearTimeout(timer); poll(); } });
})();
