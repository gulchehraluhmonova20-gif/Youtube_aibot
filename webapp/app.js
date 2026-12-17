/* ===== KanalAI WebApp ===== */
(() => {
  'use strict';

  const state = {
    tg: null,
    initData: '',
    devUser: null,
    user: null,
    catalog: [],
    tariffs: [],
    stats: { users: 0, bonus_left: 0 },
    config: {},
    orders: [],
    txs: [],
    ai: [],
    aiLoaded: false,
    aiLoading: false,
    aiError: false,
    tab: 'home',
    filter: 'all',
    topupMethod: 'Click',
    busy: false,
    sheetOpen: false,
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const esc = (value) => String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

  const fmt = (n) => {
    const num = Math.round(Number(n) || 0);
    return String(num).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  };
  const money = (n) => `${fmt(n)} so'm`;

  const icon = (name, cls = '') =>
    `<svg${cls ? ` class="${cls}"` : ''}><use href="#i-${name}"/></svg>`;

  const MONTHS = ['yan', 'fev', 'mar', 'apr', 'may', 'iyn', 'iyl', 'avg', 'sen', 'okt', 'noy', 'dek'];
  function dt(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso).slice(0, 10);
    return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
  }

  const STATUS = {
    new: { label: 'Yangi', cls: 'yellow' },
    in_progress: { label: 'Jarayonda', cls: 'blue' },
    done: { label: 'Bajarildi', cls: 'green' },
    cancelled: { label: 'Bekor', cls: 'gray' },
  };
  const statusInfo = (s) => STATUS[s] || { label: s || '—', cls: 'gray' };

  const TAGS = { Oson: 'green', Dizayn: 'accent', "O'rta": 'yellow', Premium: 'blue' };
  const tagClass = (tag) => TAGS[tag] || 'gray';

  function haptic(type = 'light') {
    try {
      const h = state.tg?.HapticFeedback;
      if (!h) return;
      if (type === 'success' || type === 'error') h.notificationOccurred(type);
      else h.impactOccurred('light');
    } catch (_) { /* ignore */ }
  }

  let toastTimer = null;
  function toast(message, type = '') {
    const el = $('#toast');
    if (!el) return;
    el.textContent = message;
    el.className = `toast show ${type}`;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = `toast ${type}`; }, 3400);
  }

  async function api(path, options = {}) {
    const headers = { Accept: 'application/json', ...(options.headers || {}) };
    if (options.body) headers['Content-Type'] = 'application/json';
    if (state.initData) headers['X-Init-Data'] = state.initData;
    if (state.devUser) headers['X-Dev-User'] = String(state.devUser);

    const res = await fetch(`/api${path}`, { ...options, headers });
    let data = {};
    try { data = await res.json(); } catch (_) { data = {}; }
    if (!res.ok) {
      const detail = data.detail;
      const message = typeof detail === 'string'
        ? detail
        : (detail && detail.message) || 'Xatolik yuz berdi';
      const error = new Error(message);
      error.status = res.status;
      error.detail = detail;
      throw error;
    }
    return data;
  }

  // ==================== Telegram ====================
  function setupTelegram() {
    const tg = window.Telegram?.WebApp;
    if (!tg) return;
    state.tg = tg;
    try {
      tg.ready();
      tg.expand();
      const light = tg.colorScheme === 'light';
      document.documentElement.dataset.theme = light ? 'light' : 'dark';
      tg.setHeaderColor(light ? '#f3f3f8' : '#08080d');
      tg.setBackgroundColor(light ? '#f3f3f8' : '#08080d');
      tg.BackButton?.onClick(() => closeSheet());
      tg.onEvent?.('themeChanged', () => {
        const isLight = tg.colorScheme === 'light';
        document.documentElement.dataset.theme = isLight ? 'light' : 'dark';
      });
    } catch (_) { /* ignore */ }
  }

  // ==================== Boot ====================
  async function boot() {
    setupTelegram();

    const tg = window.Telegram?.WebApp;
    state.initData = tg?.initData || '';

    const params = new URLSearchParams(location.search);
    const isLocal = ['localhost', '127.0.0.1', '0.0.0.0'].includes(location.hostname);
    if (!state.initData && isLocal) {
      state.devUser = params.get('dev') || '1';
    }

    if (!state.initData && !state.devUser) {
      showError({ status: 401, message: 'Ilovani Telegram bot orqali oching.' });
      return;
    }

    try {
      const data = await api('/bootstrap');
      applyBootstrap(data);

      $('#loader')?.classList.add('done');
      $('#main')?.classList.remove('hidden');

      await Promise.allSettled([loadOrders(), loadTx()]);

      const hash = location.hash.replace('#', '');
      if (hash === 'topup') {
        switchTab('home', false);
        openTopup();
      } else {
        const allowed = ['home', 'services', 'ai', 'tariffs', 'profile'];
        switchTab(allowed.includes(hash) ? hash : 'home', false);
      }

      if (state.devUser) toast('Demo rejim: test foydalanuvchi');
    } catch (error) {
      showError(error);
    }
  }

  function applyBootstrap(data) {
    state.user = data.user;
    state.catalog = data.catalog || [];
    state.tariffs = data.tariffs || [];
    state.stats = data.stats || { users: 0, bonus_left: 0 };
    state.config = data.config || {};
    renderHeader();
  }

  function showError(error) {
    $('#loader')?.classList.add('done');
    $('#main')?.classList.add('hidden');
    const screen = $('#error-screen');
    if (!screen) return;
    screen.classList.remove('hidden');

    const notSub = error?.status === 403 && error?.detail?.code === 'not_subscribed';
    const channelLink = $('#error-channel-link');
    const title = $('#error-title');

    if (notSub) {
      if (title) title.textContent = '📢 Kanalga obuna bo\'ling';
      $('#error-text').textContent = error?.detail?.message || "Botdan foydalanish uchun avval kanalga obuna bo'ling, so'ng «Qayta urinish» tugmasini bosing.";
      const url = error?.detail?.channel_url || '';
      channelLink?.classList.toggle('hidden', !url);
      if (channelLink && url) channelLink.href = url;
      $('#retry-btn')?.classList.remove('hidden');
    } else if (error?.status === 401) {
      if (title) title.textContent = 'Ilovani bot orqali oching';
      $('#error-text').textContent = "Ilova faqat Telegram bot orqali ochiladi. Botga o'tib, «Ilovani ochish» tugmasini bosing.";
      channelLink?.classList.add('hidden');
      $('#retry-btn')?.classList.add('hidden');
    } else {
      if (title) title.textContent = 'Ilovani bot orqali oching';
      $('#error-text').textContent = error?.message || "Yuklashda xatolik yuz berdi. Qayta urinib ko'ring.";
      channelLink?.classList.add('hidden');
      $('#retry-btn')?.classList.remove('hidden');
    }

    fetch('/api/health')
      .then((r) => r.json())
      .then((h) => {
        if (h?.bot_username) $('#bot-link').href = `https://t.me/${h.bot_username}`;
      })
      .catch(() => {});
  }

  // ==================== Data ====================
  async function loadOrders() {
    const data = await api('/orders');
    state.orders = data.orders || [];
  }

  async function loadTx() {
    const data = await api('/transactions');
    state.txs = data.transactions || [];
  }

  async function refreshBootstrap() {
    const data = await api('/bootstrap');
    applyBootstrap(data);
  }

  async function loadAI() {
    if (state.aiLoading) return;
    state.aiLoading = true;
    state.aiError = false;
    try {
      const data = await api('/ai/history');
      state.ai = data.messages || [];
      state.aiLoaded = true;
    } catch (error) {
      state.aiError = true;
      toast(error.message || "AI tarixini yuklab bo'lmadi", 'error');
    } finally {
      state.aiLoading = false;
      if (state.tab === 'ai') renderAI($('#content'));
    }
  }

  // ==================== Header / nav ====================
  function renderHeader() {
    const el = $('#balance-value');
    if (el && state.user) el.textContent = money(state.user.balance);
  }

  function switchTab(tab, push = true) {
    if (!['home', 'services', 'ai', 'tariffs', 'profile'].includes(tab)) tab = 'home';
    state.tab = tab;
    $$('.navbtn').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
    if (push) history.replaceState(null, '', `#${tab}`);
    render();
    window.scrollTo(0, 0);
  }

  function render() {
    if (!state.user) return;
    const el = $('#content');
    if (!el) return;
    el.className = 'content';
    if (state.tab === 'home') el.innerHTML = renderHome();
    else if (state.tab === 'services') el.innerHTML = renderServices();
    else if (state.tab === 'tariffs') el.innerHTML = renderTariffs();
    else if (state.tab === 'profile') el.innerHTML = renderProfile();
    else if (state.tab === 'ai') renderAI(el);
  }

  // ==================== Home ====================
  function renderHome() {
    const u = state.user;
    const cfg = state.config;
    const totalSlots = Number(cfg.bonus_users) || 15;
    const left = Math.max(0, Number(state.stats.bonus_left) || 0);
    const used = Math.min(totalSlots, totalSlots - left);
    const pct = Math.max(0, Math.min(100, Math.round((used / totalSlots) * 100)));

    let bonusTitle = 'Ilk 15 foydalanuvchi bonusi';
    let bonusText = `Qolgan ${left} ta o'rin. Yangi hisob ochganingizda ${money(cfg.bonus_amount)} avtomatik beriladi.`;
    if (u.bonus_received) {
      bonusTitle = 'Bonus hisobingizga qo\'shildi ✅';
      bonusText = `+${money(cfg.bonus_amount)} — xizmatlar va AI chat uchun ishlatishingiz mumkin.`;
    } else if (left <= 0) {
      bonusTitle = 'Ilk 15 bonusi tarqatildi';
      bonusText = 'Yangi aksiyalar va chegirmalar tez orada. Kanalingizni hoziroq boshlang!';
    }

    const tariff = state.tariffs.find((t) => t.code === u.tariff) || { title: u.tariff_title };
    const recent = state.orders.slice(0, 3);

    return `
      <div class="tab">
        <section class="hero">
          <div class="hero-eyebrow">${icon('bolt')} KanalAI studio</div>
          <h1>YouTube kanalingizni bugun boshlang</h1>
          <p>AI bilan nom, tavsif, banner va kontent g'oyalarini yarating. Dizayn xizmatlari — ${money(2000)}dan.</p>
          <div class="hero-actions">
            <button class="btn light" data-action="go-ai">${icon('spark')} AI bilan boshlash</button>
            <button class="btn ghost" data-action="go-services">Xizmatlar</button>
          </div>
        </section>

        <section class="card balance-card mt12">
          <div class="balance-icon">${icon('wallet')}</div>
          <div class="grow">
            <div class="balance-label">Balans</div>
            <div class="balance-amount">${money(u.balance)}</div>
            <div class="balance-sub">${esc(u.tariff_title)} tarifi${u.ai_credits ? ` · 🎁 ${u.ai_credits} AI xabar` : ''}</div>
          </div>
          <button class="mini-btn" data-action="open-topup" aria-label="Balansni to'ldirish">${icon('arrow')}</button>
        </section>

        <section class="card bonus-card mt12">
          <div class="bonus-emoji">🎁</div>
          <div class="grow">
            <div class="bonus-title">${esc(bonusTitle)}</div>
            <div class="bonus-text">${esc(bonusText)}</div>
            <div class="bonus-progress"><span style="width:${pct}%"></span></div>
          </div>
        </section>

        <div class="section-head"><h2>Tezkor amallar</h2></div>
        <div class="quick-grid">
          <button class="quick" data-action="go-ai"><span class="quick-ic" style="color:var(--accent)">${icon('spark')}</span><span>AI chat</span></button>
          <button class="quick" data-action="go-services"><span class="quick-ic" style="color:#9a9aff">${icon('grid')}</span><span>Xizmatlar</span></button>
          <button class="quick" data-action="go-tariffs"><span class="quick-ic" style="color:var(--yellow)">${icon('star')}</span><span>Tariflar</span></button>
          <button class="quick" data-action="open-topup"><span class="quick-ic" style="color:var(--green)">${icon('wallet')}</span><span>To'ldirish</span></button>
        </div>

        <div class="section-head"><h2>Tarifingiz</h2><button class="link" data-action="go-tariffs">Barchasi ${icon('arrow')}</button></div>
        <section class="card tariff-mini">
          <div class="tariff-mini-ic">${icon('star')}</div>
          <div class="grow">
            <div class="tariff-mini-title">${esc(u.tariff_title)}</div>
            <div class="tariff-mini-sub">${u.tariff === 'free'
              ? "Pro yoki Ultra Pro bilan 20% gacha tejang"
              : `${u.days_left} kun qoldi · xizmatlarga ${u.discount}% chegirma`}</div>
            ${u.tariff !== 'free' ? `<div class="progress"><span style="width:${Math.min(100, Math.round((u.days_left / 30) * 100))}%"></span></div>` : ''}
          </div>
          <button class="buy-btn" data-action="go-tariffs">${u.tariff === 'free' ? 'Tanlash' : 'Uzaytirish'}</button>
        </section>

        <div class="section-head"><h2>Oxirgi buyurtmalar</h2><button class="link" data-action="go-profile">Barchasi ${icon('arrow')}</button></div>
        ${recent.length
          ? `<div class="card list-card">${recent.map(orderRow).join('')}</div>`
          : `<div class="card empty"><span class="big">📦</span>Hali buyurtma yo'q.<br>Xizmatlar bo'limidan birinchisini tanlang.<div class="mt12"><button class="btn sm" data-action="go-services">Xizmatlarni ko'rish</button></div></div>`}

        <p class="center tiny muted mt16">👥 ${fmt(state.stats.users)} ta ijodkor KanalAI bilan · ${esc(tariff.title)} tarifi</p>
      </div>`;
  }

  function orderRow(o) {
    const svc = state.catalog.find((s) => s.key === o.service_key);
    const st = statusInfo(o.status);
    return `<div class="order-item" data-action="open-order-detail" data-id="${o.id}" style="cursor:pointer">
      <div class="order-ic">${esc(svc?.icon || '🛠')}</div>
      <div class="grow">
        <div class="order-title">${esc(o.title)}</div>
        <div class="order-meta">#${o.id} · ${dt(o.created_at)}${o.result ? ' · Natijani ko\'rish' : ''}</div>
      </div>
      <div>
        <div class="order-price">${money(o.price)}</div>
        <div class="order-status"><span class="chip ${st.cls}">${esc(st.label)}</span></div>
      </div>
    </div>`;
  }

  function openOrderDetail(id) {
    const o = state.orders.find((x) => Number(x.id) === Number(id));
    if (!o) return;
    const st = statusInfo(o.status);
    openSheet(`
      ${sheetHead(o.title, `#${o.id} · ${st.label}`)}
      <div class="summary">
        <div class="summary-row"><span>Holat</span><b>${esc(st.label)}</b></div>
        <div class="summary-row"><span>Narx</span><b>${money(o.price)}</b></div>
        ${o.details ? `<div class="summary-row"><span>Izoh</span><b>${esc(o.details)}</b></div>` : ''}
      </div>
      ${o.result ? `<div class="field-label">Tayyor natija</div><div class="summary" style="white-space:pre-wrap;line-height:1.5;font-size:13.5px">${esc(o.result)}</div>` : ''}
      <div class="note-box">${icon('info')}<span>${o.result ? "Natija Telegram botingizga ham yuborildi." : "Buyurtma jarayonda. Tayyor bo'lgach botga yuboriladi."}</span></div>
    `);
  }

  // ==================== Services ====================
  function renderServices() {
    const u = state.user;
    const filters = ['all', 'Oson', 'Dizayn', "O'rta", 'Premium'];
    const items = state.catalog.filter((s) => state.filter === 'all' || s.tag === state.filter);

    return `
      <div class="tab">
        <div class="page-title">
          <h1>Xizmatlar</h1>
          <p>Kanalingizni 0 dan ochish uchun tayyor xizmatlar. Ko'pchiligi AI orqali bir necha soniyada tayyor bo'ladi.</p>
        </div>
        ${u.discount > 0 ? `<div class="discount-banner">${icon('check')} ${esc(u.tariff_title)} tarifi faol — barcha xizmatlarga ${u.discount}% chegirma!</div>` : ''}
        <div class="filters">
          ${filters.map((f) => `<button class="filter ${state.filter === f ? 'active' : ''}" data-action="filter" data-filter="${esc(f)}">${f === 'all' ? 'Barchasi' : esc(f)}</button>`).join('')}
        </div>
        <div class="service-list">
          ${items.length ? items.map(serviceCard).join('') : '<div class="card empty">Bu bo\'limda hozircha xizmat yo\'q.</div>'}
        </div>
        <p class="center tiny muted mt16">Tayyor natija darhol Telegram botingizga yuboriladi.</p>
      </div>`;
  }

  function serviceCard(s) {
    const old = s.discount > 0 ? `<span class="price-old">${money(s.price)}</span>` : '';
    return `<article class="service">
      <div class="service-ic">${esc(s.icon)}</div>
      <div class="service-body">
        <div class="service-top">
          <span class="service-title">${esc(s.title)}</span>
          <span class="chip ${tagClass(s.tag)}">${esc(s.tag)}</span>
        </div>
        <div class="service-desc">${esc(s.desc)}</div>
        <div class="service-meta">${icon('clock')} ${esc(s.eta)}</div>
        <div class="service-foot">
          <div class="price-wrap"><span class="price">${money(s.final_price)}</span>${old}</div>
          <button class="buy-btn accent" data-action="open-order" data-key="${esc(s.key)}">Buyurtma ${icon('arrow')}</button>
        </div>
      </div>
    </article>`;
  }

  // ==================== AI ====================
  function formatAIText(raw) {
    let s = esc(raw);
    s = s.replace(/^#{1,3}\s+(.+)$/gm, '<b>$1</b>');
    s = s.replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>');
    s = s.replace(/`([^`\n]+)`/g, '<code>$1</code>');
    s = s.replace(/^[*-]\s+/gm, '• ');
    s = s.replace(/^---+$/gm, '──────────');
    return s;
  }

  function aiMsgHtml(role, content, cls = '') {
    const extra = cls ? ` ${cls}` : '';
    if (role === 'user') {
      return `<div class="msg user${extra}">${esc(content)}</div>`;
    }
    return `<div class="ai-row">
      <span class="ai-mini">${icon('spark')}</span>
      <div class="msg bot${extra}">${formatAIText(content)}</div>
    </div>`;
  }

  function aiTypingHtml(id = '') {
    return `<div class="ai-row"${id ? ` id="${id}"` : ''}>
      <span class="ai-mini">${icon('spark')}</span>
      <div class="msg bot typing-msg"><span class="typing"><i></i><i></i><i></i></span><span class="typing-label">yozmoqda…</span></div>
    </div>`;
  }

  function aiSideInfo(u, price) {
    if (u.ai_credits) {
      return {
        cls: 'green',
        chip: `🎁 ${u.ai_credits}`,
        meta: `Sovg'a xabarlar: ${u.ai_credits} ta`,
      };
    }
    return {
      cls: 'accent',
      chip: `⚡ ${money(price)}`,
      meta: `Balans: ${money(u.balance)}`,
    };
  }

  function renderAI(el) {
    if (!state.aiLoaded && !state.aiLoading && !state.aiError) loadAI();

    const u = state.user;
    const price = Number(state.config.message_price) || 400;
    const side = aiSideInfo(u, price);

    el.innerHTML = `
      <div class="ai-wrap tab">
        <div class="ai-head">
          <div class="ai-avatar">${icon('spark')}<i class="ai-pulse"></i></div>
          <div class="grow">
            <div class="ai-head-title">KanalAI yordamchi <span class="online-pill"><i></i>onlayn</span></div>
            <div class="ai-head-sub" id="ai-meta">${esc(side.meta)}</div>
          </div>
          <span class="ai-side-chip ${side.cls}" id="ai-side">${esc(side.chip)}</span>
        </div>

        <div class="ai-messages" id="ai-messages">${aiMessagesHtml()}</div>

        <div class="ai-suggests">
          <button class="suggest" data-action="ai-suggest" data-text="YouTube kanalim uchun esda qoladigan 5 ta nom taklif qil">✨ Nom taklif qil</button>
          <button class="suggest" data-action="ai-suggest" data-text="YouTube kanalim uchun banner matni va tavsif yozib ber">🖼 Banner + tavsif</button>
          <button class="suggest" data-action="ai-suggest" data-text="Kanalim uchun 5 ta video g'oya va ssenariy rejasi tuz">🎬 Video g'oyalar</button>
          <button class="suggest" data-action="ai-suggest" data-text="Videolarim uchun SEO teglar va hashtaglar tayyorla">🔍 SEO teglar</button>
        </div>

        <div class="ai-inputbar">
          <textarea id="ai-input" rows="1" maxlength="1500" enterkeyhint="send" placeholder="Savolingizni yozing..." ${!state.aiLoaded ? 'disabled' : ''}></textarea>
          <button class="send-btn" id="ai-send" data-action="ai-send" ${!state.aiLoaded ? 'disabled' : ''} aria-label="Yuborish">${icon('send')}</button>
        </div>
        <div class="ai-note">Har bir xabar ${money(price)} · javoblar AI yordamida tayyorlanadi</div>
      </div>`;

    bindAI();
    requestAnimationFrame(scrollAIBottom);
  }

  function aiMessagesHtml() {
    if (state.aiError) {
      return `${aiMsgHtml('bot', "⚠️ AI tarixini yuklab bo'lmadi. Qayta urinib ko'ring.", 'error')}
        <div class="ai-actions"><button class="btn sm ghost" data-action="retry-ai">Qayta urinish</button></div>`;
    }
    if (!state.aiLoaded) {
      return aiTypingHtml();
    }
    if (!state.ai.length) {
      return aiMsgHtml('bot', `Salom, ${state.user.first_name}! 👋

Men KanalAI yordamchisiman. YouTube kanalingizni ochish va rivojlantirishda yordam beraman:
• kanal nomi va tavsifi
• banner va avatar g'oyalari
• video g'oyalar va ssenariylar
• SEO teglar va hashtaglar

Nimadan boshlaymiz?`);
    }
    return state.ai.map((m) => aiMsgHtml(m.role === 'user' ? 'user' : 'bot', m.content)).join('');
  }

  function bindAI() {
    const input = $('#ai-input');
    if (!input) return;
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendAI(input.value);
      }
    });
    input.addEventListener('input', () => {
      input.style.height = 'auto';
      input.style.height = `${Math.min(input.scrollHeight, 110)}px`;
    });
  }

  function scrollAIBottom() {
    const box = $('#ai-messages');
    if (box) box.scrollTop = box.scrollHeight;
  }

  function updateAIMeta() {
    const u = state.user;
    const price = Number(state.config.message_price) || 400;
    const side = aiSideInfo(u, price);
    const meta = $('#ai-meta');
    const chip = $('#ai-side');
    if (meta) meta.textContent = side.meta;
    if (chip) {
      chip.textContent = side.chip;
      chip.className = `ai-side-chip ${side.cls}`;
    }
  }

  async function sendAI(raw) {
    const text = String(raw || '').trim();
    if (!text || state.busy || !state.aiLoaded) return;

    state.busy = true;
    const input = $('#ai-input');
    const sendBtn = $('#ai-send');
    if (input) input.value = '';
    if (sendBtn) sendBtn.disabled = true;

    state.ai.push({ role: 'user', content: text });
    const box = $('#ai-messages');
    if (box) {
      box.insertAdjacentHTML('beforeend',
        `${aiMsgHtml('user', text)}${aiTypingHtml('ai-typing')}`);
      scrollAIBottom();
    }

    try {
      const res = await api('/ai', { method: 'POST', body: JSON.stringify({ message: text }) });
      state.user = res.user;
      state.ai.push({ role: 'assistant', content: res.answer });
      renderHeader();
      $('#ai-typing')?.remove();
      if (box) {
        box.insertAdjacentHTML('beforeend', aiMsgHtml('bot', res.answer));
        scrollAIBottom();
      }
      updateAIMeta();
      haptic('success');
    } catch (error) {
      $('#ai-typing')?.remove();
      if (box) {
        box.insertAdjacentHTML('beforeend', aiMsgHtml('bot', `⚠️ ${error.message}`, 'error'));
        if (error.status === 402) {
          box.insertAdjacentHTML('beforeend',
            `<div class="ai-actions"><button class="btn sm" data-action="open-topup">Balansni to'ldirish</button></div>`);
        }
        scrollAIBottom();
      }
      handleError(error, false);
    } finally {
      state.busy = false;
      if (sendBtn) sendBtn.disabled = false;
      if (input) {
        input.style.height = 'auto';
        input.focus();
      }
    }
  }

  // ==================== Tariffs ====================
  function renderTariffs() {
    const u = state.user;
    const rank = { free: 0, pro: 1, ultra: 2 };

    return `
      <div class="tab">
        <div class="page-title">
          <h1>Tariflar</h1>
          <p>Tejash va tezroq xizmat uchun tarif tanlang. To'lov balansdan yechiladi.</p>
        </div>
        ${state.tariffs.map((t) => {
          const current = u.tariff === t.code;
          const popular = t.code === 'pro';
          const blocked = rank[t.code] < rank[u.tariff];
          let label = 'Sotib olish';
          let disabled = '';
          if (t.code === 'free') { label = current ? 'Joriy tarif' : 'Boshlang\'ich'; disabled = 'disabled'; }
          else if (current) { label = 'Uzaytirish'; }
          else if (blocked) { label = `${u.tariff_title} faol`; disabled = 'disabled'; }
          const priceText = t.price === 0 ? 'Bepul' : money(t.price);
          return `<section class="tariff-card ${popular ? 'popular' : ''} ${current ? 'current' : ''}">
            <div class="tariff-top">
              <div>
                <div class="tariff-name">${esc(t.title)} ${current ? '<span class="chip green">faol</span>' : ''}</div>
                <div class="tariff-price">${priceText}${t.price ? ' <small>/ 30 kun</small>' : ''}</div>
              </div>
              <span class="chip ${popular ? 'accent' : t.code === 'ultra' ? 'blue' : 'gray'}">${esc(t.badge)}</span>
            </div>
            <ul class="tariff-features">
              ${t.features.map((f) => `<li>${icon('check')}<span>${esc(f)}</span></li>`).join('')}
            </ul>
            <button class="btn ${popular ? '' : 'ghost'}" data-action="open-tariff" data-code="${esc(t.code)}" ${disabled}>${esc(label)}</button>
          </section>`;
        }).join('')}
        <div class="note-box mt16">${icon('info')}
          <span>Tarif 30 kunga faollashadi. Sovg'a AI xabarlar tarif muddati tugagach ham saqlanadi. To'lovni avval balansga qo'shishingiz mumkin.</span>
        </div>
        <p class="center tiny muted mt16">Savol bo'lsa botga yozing — admin yordam beradi.</p>
      </div>`;
  }

  // ==================== Profile ====================
  function renderProfile() {
    const u = state.user;
    const initial = esc((u.first_name || 'K').trim().charAt(0).toUpperCase());
    const support = state.config.support;

    return `
      <div class="tab">
        <section class="card profile-card">
          <div class="avatar">${initial}</div>
          <div class="grow">
            <div class="profile-name">${esc(u.first_name)}</div>
            <div class="profile-user">${u.username ? `@${esc(u.username)}` : 'Telegram foydalanuvchi'} · ID ${u.tg_id}</div>
            <div class="mt8"><span class="chip ${u.tariff === 'free' ? 'gray' : 'accent'}">${esc(u.tariff_title)}</span>${u.is_admin ? ' <span class="chip yellow">admin</span>' : ''}</div>
          </div>
        </section>

        <div class="profile-stats">
          <div class="pstat"><b>${money(u.balance)}</b><span>Balans</span></div>
          <div class="pstat"><b>${state.orders.length}</b><span>Buyurtma</span></div>
          <div class="pstat"><b>${u.ai_credits}</b><span>AI xabar</span></div>
        </div>

        <div class="btn-row mt12">
          <button class="btn" data-action="open-topup">${icon('wallet')} To'ldirish</button>
          ${support ? `<a class="btn ghost" href="https://t.me/${esc(support)}" target="_blank" rel="noopener">${icon('info')} Yordam</a>` : `<button class="btn ghost" data-action="support">${icon('info')} Yordam</button>`}
        </div>

        <div class="section-head"><h2>Buyurtmalarim</h2><span class="tiny muted">${state.orders.length} ta</span></div>
        ${state.orders.length
          ? `<div class="card list-card">${state.orders.slice(0, 12).map(orderRow).join('')}</div>`
          : `<div class="card empty"><span class="big">📦</span>Hali buyurtma yo'q.</div>`}

        <div class="section-head"><h2>To'lovlar tarixi</h2><span class="tiny muted">oxirgi ${Math.min(state.txs.length, 15)}</span></div>
        ${state.txs.length
          ? `<div class="card list-card">${state.txs.slice(0, 15).map(txRow).join('')}</div>`
          : `<div class="card empty"><span class="big">💳</span>Hozircha amallar yo'q.</div>`}

        <div class="note-box mt16">${icon('info')}
          <span>Balansni to'ldirish uchun so'rov yuboring. Admin to'lovni tasdiqlagach, mablag' avtomatik qo'shiladi. Click / Payme / naqd.</span>
        </div>
        <p class="center tiny muted mt16">KanalAI · YouTube studio · v1.0</p>
      </div>`;
  }

  function txRow(t) {
    const plus = t.amount > 0;
    const ic = t.kind === 'ai' ? '🤖' : t.kind === 'order' ? '📦' : t.kind === 'tariff' ? '⭐' : t.kind === 'bonus' ? '🎁' : '💰';
    return `<div class="list-row">
      <div class="list-ic">${ic}</div>
      <div class="grow">
        <div class="list-title">${esc(t.note || t.kind)}</div>
        <div class="list-sub">${dt(t.created_at)}</div>
      </div>
      <div class="list-amount ${plus ? 'plus' : 'minus'}">${plus ? '+' : ''}${money(t.amount)}</div>
    </div>`;
  }

  // ==================== Sheet ====================
  function openSheet(html) {
    const sheet = $('#sheet');
    const content = $('#sheet-content');
    if (!sheet || !content) return;
    content.innerHTML = html;
    sheet.classList.add('open');
    sheet.setAttribute('aria-hidden', 'false');
    $('#sheet-backdrop')?.classList.add('open');
    document.body.classList.add('sheet-open');
    state.sheetOpen = true;
    try { state.tg?.BackButton?.show(); } catch (_) {}
  }

  function closeSheet() {
    const sheet = $('#sheet');
    if (!sheet || !state.sheetOpen) return;
    sheet.classList.remove('open');
    sheet.setAttribute('aria-hidden', 'true');
    $('#sheet-backdrop')?.classList.remove('open');
    document.body.classList.remove('sheet-open');
    state.sheetOpen = false;
    try { state.tg?.BackButton?.hide(); } catch (_) {}
  }

  function sheetHead(title, subtitle = '') {
    return `<div class="sheet-head">
      <div>
        <div class="sheet-title">${esc(title)}</div>
        ${subtitle ? `<div class="sheet-sub">${esc(subtitle)}</div>` : ''}
      </div>
      <button class="sheet-close" data-action="close-sheet" aria-label="Yopish">${icon('close')}</button>
    </div>`;
  }

  function openOrder(key) {
    const s = state.catalog.find((x) => x.key === key);
    if (!s) return;
    const after = state.user.balance - s.final_price;
    const discount = s.price - s.final_price;

    openSheet(`
      ${sheetHead(s.title, `${s.tag} · ${s.eta}`)}
      <div class="summary">
        <div class="summary-row"><span>Xizmat narxi</span><b>${money(s.price)}</b></div>
        ${discount > 0 ? `<div class="summary-row"><span>${esc(state.user.tariff_title)} chegirmasi</span><b class="green">−${money(discount)}</b></div>` : ''}
        <div class="summary-row total"><span>Jami</span><b>${money(s.final_price)}</b></div>
        <div class="summary-row"><span>Balansingiz</span><b>${money(state.user.balance)}</b></div>
        <div class="summary-row"><span>Qoladi</span><b class="${after >= 0 ? 'green' : ''}" style="${after < 0 ? 'color:var(--red)' : ''}">${money(after)}</b></div>
      </div>
      <label class="field-label" for="order-details">Qo'shimcha ma'lumot (ixtiyoriy)</label>
      <textarea id="order-details" class="field" rows="4" maxlength="1000" placeholder="Kanal nomi, yo'nalish, ranglar, istaklaringiz..."></textarea>
      ${after < 0 ? `<div class="warn">Balans yetarli emas. Avval balansni to'ldiring yoki arzonroq xizmatni tanlang.</div>` : ''}
      ${after < 0
        ? `<button class="btn" data-action="open-topup">${icon('wallet')} Balansni to'ldirish</button>`
        : `<button class="btn" data-action="submit-order" data-key="${esc(s.key)}">Buyurtma berish — ${money(s.final_price)}</button>`}
      <div class="note-box">${icon('info')}<span>Buyurtma AI orqali tezkor tayyorlanib Telegram botingizga yuboriladi (dizayn kerak bo'lsa admin ham qo'shiladi).</span></div>
    `);
  }

  function openTopup(need = 0) {
    const cfg = state.config;
    const min = Number(cfg.min_topup) || 5000;
    const max = Number(cfg.max_topup) || 500000;
    let amount = Number(need) > 0 ? Math.ceil(Number(need) / 1000) * 1000 : 20000;
    amount = Math.max(min, Math.min(max, amount));
    state.topupMethod = 'Click';
    const quick = [20000, 30000, 50000, 100000];

    openSheet(`
      ${sheetHead("Balansni to'ldirish", 'So\'rov yuboring — admin to\'lovni tasdiqlaydi')}
      <label class="field-label" for="topup-amount">Summa (so'm)</label>
      <input id="topup-amount" class="field" type="number" inputmode="numeric" min="${min}" max="${max}" step="1000" value="${amount}">
      <div class="amount-grid">
        ${quick.map((q) => `<button class="amount-chip ${q === amount ? 'active' : ''}" data-action="amount" data-amount="${q}">${fmt(q)}</button>`).join('')}
      </div>
      <label class="field-label">To'lov usuli</label>
      <div class="method-grid">
        ${(cfg.topup_methods || ['Click', 'Payme', 'Naqd']).map((m) => {
          const emoji = m === 'Click' ? '🔵' : m === 'Payme' ? '🟢' : '💵';
          return `<button class="method ${m === state.topupMethod ? 'active' : ''}" data-action="method" data-method="${esc(m)}"><span>${emoji}</span>${esc(m)}</button>`;
        }).join('')}
      </div>
      <div class="summary">
        <div class="summary-row"><span>Minimal</span><b>${money(min)}</b></div>
        <div class="summary-row"><span>Maksimal</span><b>${money(max)}</b></div>
        <div class="summary-row total"><span>Balansingiz</span><b>${money(state.user.balance)}</b></div>
      </div>
      <button class="btn" data-action="submit-topup">So'rov yuborish</button>
      <div class="note-box">${icon('info')}<span>To'lovni Click yoki Payme orqali amalga oshirib, so'rovni yuboring. Admin tasdiqlagach mablag' balansingizga tushadi (odatda 5–15 daqiqa).</span></div>
    `);
  }

  function openTariff(code) {
    const t = state.tariffs.find((x) => x.code === code);
    if (!t || t.code === 'free') return;
    const after = state.user.balance - t.price;
    const current = state.user.tariff === t.code;

    openSheet(`
      ${sheetHead(`${t.title} tarifi`, current ? 'Amaldagi tarifni 30 kunga uzaytirish' : '30 kunlik tarif')}
      <div class="summary">
        <div class="summary-row"><span>Tarif narxi</span><b>${money(t.price)}</b></div>
        <div class="summary-row"><span>Sovg'a AI xabarlar</span><b class="green">+${t.ai_credits} ta</b></div>
        <div class="summary-row"><span>Xizmatlarga chegirma</span><b class="green">${t.discount}%</b></div>
        <div class="summary-row total"><span>Balansingiz</span><b>${money(state.user.balance)}</b></div>
        <div class="summary-row"><span>Qoladi</span><b class="${after >= 0 ? 'green' : ''}" style="${after < 0 ? 'color:var(--red)' : ''}">${money(after)}</b></div>
      </div>
      <ul class="tariff-features" style="margin-top:14px">
        ${t.features.map((f) => `<li>${icon('check')}<span>${esc(f)}</span></li>`).join('')}
      </ul>
      ${after < 0 ? `<div class="warn">Balans yetarli emas. Avval balansni to'ldiring.</div>
        <button class="btn" data-action="open-topup">${icon('wallet')} Balansni to'ldirish</button>`
        : `<button class="btn" data-action="submit-tariff" data-code="${esc(t.code)}">${current ? 'Uzaytirish' : 'Sotib olish'} — ${money(t.price)}</button>`}
      <div class="note-box">${icon('info')}<span>Tarif faollashgach barcha xizmatlarga chegirma va sovg'a AI xabarlar darhol qo'shiladi.</span></div>
    `);
  }

  // ==================== Actions ====================
  async function submitOrder(key, btn) {
    if (state.busy) return;
    const details = $('#order-details')?.value.trim() || '';
    const original = btn.innerHTML;
    state.busy = true;
    btn.disabled = true;
    btn.textContent = 'Yuborilmoqda...';

    try {
      const res = await api('/orders', {
        method: 'POST',
        body: JSON.stringify({ service_key: key, details }),
      });
      state.user = res.user;
      renderHeader();
      await loadOrders();
      await loadTx().catch(() => {});
      closeSheet();
      render();
      toast(res.message || 'Buyurtma qabul qilindi ✅', 'success');
      haptic('success');
      if (res.order?.result && res.order?.status === 'done') {
        openOrderDetail(res.order.id);
      }
    } catch (error) {
      handleError(error);
    } finally {
      state.busy = false;
      if (btn.isConnected) {
        btn.disabled = false;
        btn.innerHTML = original;
      }
    }
  }

  async function submitTopup(btn) {
    if (state.busy) return;
    const input = $('#topup-amount');
    const amount = Math.round(Number(input?.value || 0));
    const min = Number(state.config.min_topup) || 5000;
    const max = Number(state.config.max_topup) || 500000;

    if (!amount || amount < min) {
      toast(`Minimal summa — ${money(min)}`, 'error');
      return;
    }
    if (amount > max) {
      toast(`Maksimal summa — ${money(max)}`, 'error');
      return;
    }

    const original = btn.innerHTML;
    state.busy = true;
    btn.disabled = true;
    btn.textContent = 'Yuborilmoqda...';

    try {
      const res = await api('/topup', {
        method: 'POST',
        body: JSON.stringify({ amount, method: state.topupMethod }),
      });
      closeSheet();
      toast(res.message || "So'rov yuborildi ✅", 'success');
      haptic('success');
    } catch (error) {
      handleError(error, false);
    } finally {
      state.busy = false;
      if (btn.isConnected) {
        btn.disabled = false;
        btn.innerHTML = original;
      }
    }
  }

  async function submitTariff(code, btn) {
    if (state.busy) return;
    const original = btn.innerHTML;
    state.busy = true;
    btn.disabled = true;
    btn.textContent = 'Faollashtirilmoqda...';

    try {
      const res = await api('/tariffs/buy', {
        method: 'POST',
        body: JSON.stringify({ code }),
      });
      closeSheet();
      await refreshBootstrap();
      await Promise.allSettled([loadOrders(), loadTx()]);
      render();
      toast(res.message || 'Tarif faollashtirildi ✅', 'success');
      haptic('success');
    } catch (error) {
      handleError(error);
    } finally {
      state.busy = false;
      if (btn.isConnected) {
        btn.disabled = false;
        btn.innerHTML = original;
      }
    }
  }

  function handleError(error, openTopupSheet = true) {
    const detail = error?.detail;
    const message = (detail && typeof detail === 'object' && detail.message)
      || (typeof detail === 'string' ? detail : error?.message)
      || 'Xatolik yuz berdi';
    toast(message, 'error');
    haptic('error');
    if (openTopupSheet && error?.status === 402) {
      openTopup(detail?.need || 0);
    }
  }

  // ==================== Events ====================
  function onAction(action, el) {
    switch (action) {
      case 'go-ai': switchTab('ai'); break;
      case 'go-services': switchTab('services'); break;
      case 'go-tariffs': switchTab('tariffs'); break;
      case 'go-profile': switchTab('profile'); break;
      case 'open-topup': openTopup(Number(el.dataset.need || 0)); break;
      case 'open-order': openOrder(el.dataset.key); break;
      case 'open-order-detail': openOrderDetail(el.dataset.id); break;
      case 'open-tariff': openTariff(el.dataset.code); break;
      case 'close-sheet': closeSheet(); break;
      case 'submit-order': submitOrder(el.dataset.key, el); break;
      case 'submit-topup': submitTopup(el); break;
      case 'submit-tariff': submitTariff(el.dataset.code, el); break;
      case 'filter':
        state.filter = el.dataset.filter;
        render();
        break;
      case 'ai-send': sendAI($('#ai-input')?.value); break;
      case 'ai-suggest': sendAI(el.dataset.text); break;
      case 'retry-ai':
        state.aiLoaded = false;
        state.aiError = false;
        renderAI($('#content'));
        break;
      case 'amount': {
        const input = $('#topup-amount');
        if (input) input.value = el.dataset.amount;
        $$('.amount-chip').forEach((c) => c.classList.toggle('active', c === el));
        break;
      }
      case 'method':
        state.topupMethod = el.dataset.method;
        $$('.method').forEach((m) => m.classList.toggle('active', m === el));
        break;
      case 'support':
        toast(state.config.support ? `@${state.config.support}` : "Savolingizni botga yozing — admin javob beradi.");
        break;
      default: break;
    }
  }

  document.addEventListener('click', (event) => {
    const navBtn = event.target.closest('[data-tab]');
    if (navBtn) {
      switchTab(navBtn.dataset.tab);
      return;
    }
    const actionEl = event.target.closest('[data-action]');
    if (!actionEl) return;
    event.preventDefault();
    onAction(actionEl.dataset.action, actionEl);
  });

  $('#sheet-backdrop')?.addEventListener('click', closeSheet);
  $('#retry-btn')?.addEventListener('click', () => location.reload());
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeSheet();
  });
  window.addEventListener('hashchange', () => {
    const hash = location.hash.replace('#', '');
    if (['home', 'services', 'ai', 'tariffs', 'profile'].includes(hash) && hash !== state.tab) {
      switchTab(hash, false);
    }
  });

  boot();
})();
