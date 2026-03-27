const API = '/api/v1';
let currentDays = 7;
let customDateFrom = null;
let customDateTo = null;
let chartInstances = {};

const PLATFORM_ICONS = {
    youtube: `<svg viewBox="0 0 24 24" fill="#ff0000"><path d="M23.5 6.2a3 3 0 0 0-2.1-2.1C19.5 3.5 12 3.5 12 3.5s-7.5 0-9.4.6A3 3 0 0 0 .5 6.2 31.9 31.9 0 0 0 0 12a31.9 31.9 0 0 0 .5 5.8 3 3 0 0 0 2.1 2.1c1.9.6 9.4.6 9.4.6s7.5 0 9.4-.6a3 3 0 0 0 2.1-2.1A31.9 31.9 0 0 0 24 12a31.9 31.9 0 0 0-.5-5.8zM9.6 15.6V8.4l6.3 3.6-6.3 3.6z"/></svg>`,
    tiktok: `<svg viewBox="0 0 24 24" fill="#00f2ea"><path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-2.88 2.5 2.89 2.89 0 0 1 0-5.78c.28 0 .56.04.82.1V9a6.34 6.34 0 0 0-.82-.05A6.34 6.34 0 0 0 3.15 15a6.34 6.34 0 0 0 6.34 6.34 6.34 6.34 0 0 0 6.34-6.34V8.87a8.28 8.28 0 0 0 3.76.9V6.69z"/></svg>`,
    instagram: `<svg viewBox="0 0 24 24" fill="#e1306c"><path d="M12 2.16c3.2 0 3.58.01 4.85.07 3.25.15 4.77 1.69 4.92 4.92.06 1.27.07 1.65.07 4.85 0 3.2-.01 3.58-.07 4.85-.15 3.23-1.66 4.77-4.92 4.92-1.27.06-1.64.07-4.85.07-3.2 0-3.58-.01-4.85-.07-3.26-.15-4.77-1.7-4.92-4.92C2.17 15.58 2.16 15.2 2.16 12c0-3.2.01-3.58.07-4.85C2.38 3.86 3.9 2.31 7.15 2.23 8.42 2.17 8.8 2.16 12 2.16zM12 0C8.74 0 8.33.01 7.05.07 2.7.27.27 2.7.07 7.05.01 8.33 0 8.74 0 12s.01 3.67.07 4.95c.2 4.36 2.62 6.78 6.98 6.98C8.33 23.99 8.74 24 12 24s3.67-.01 4.95-.07c4.35-.2 6.78-2.62 6.98-6.98.06-1.28.07-1.69.07-4.95s-.01-3.67-.07-4.95c-.2-4.35-2.62-6.78-6.98-6.98C15.67.01 15.26 0 12 0zm0 5.84a6.16 6.16 0 1 0 0 12.32 6.16 6.16 0 0 0 0-12.32zM12 16a4 4 0 1 1 0-8 4 4 0 0 1 0 8zm6.4-11.85a1.44 1.44 0 1 0 0 2.88 1.44 1.44 0 0 0 0-2.88z"/></svg>`,
};

const CHART_COLORS = {
    followers: { line: '#6c5ce7', bg: 'rgba(108, 92, 231, 0.2)' },
    views:     { line: '#00b4d8', bg: 'rgba(0, 180, 216, 0.2)' },
    likes:     { line: '#ff6b6b', bg: 'rgba(255, 107, 107, 0.2)' },
    posts:     { line: '#00d68f', bg: 'rgba(0, 214, 143, 0.2)' },
};

function fmt(n) {
    if (n == null) return '—';
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M';
    if (n >= 1_000) return (n / 1_000).toFixed(1) + 'K';
    return n.toString();
}

function timeAgo(iso) {
    if (!iso) return '—';
    const diff = Date.now() - new Date(iso).getTime();
    const m = Math.floor(diff / 60000);
    if (m < 60) return `${m}м назад`;
    const h = Math.floor(m / 60);
    if (h < 24) return `${h}ч назад`;
    return `${Math.floor(h / 24)}д назад`;
}

function formatDate(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', year: 'numeric' });
}

async function fetchJSON(url) {
    const r = await fetch(url);
    return r.json();
}

function isCustomDates() { return customDateFrom || customDateTo; }

function buildDateParams() {
    if (customDateFrom && customDateTo) return `date_from=${customDateFrom}&date_to=${customDateTo}`;
    if (customDateFrom) return `date_from=${customDateFrom}`;
    if (customDateTo) return `date_to=${customDateTo}&days=${currentDays}`;
    return `days=${currentDays}`;
}

function getPeriodLabel() {
    if (customDateFrom && customDateTo) return `${customDateFrom} — ${customDateTo}`;
    if (customDateFrom) return `с ${customDateFrom}`;
    if (customDateTo) return `до ${customDateTo} (${currentDays}д)`;
    return `${currentDays}д`;
}

async function init() {
    const dp = buildDateParams();
    const [latest, deltas, status, comments] = await Promise.all([
        fetchJSON(`${API}/metrics/latest`),
        fetchJSON(`${API}/metrics/delta?${dp}`),
        fetchJSON(`${API}/metrics/status`),
        fetchJSON(`${API}/feed/comments?limit=50${customDateFrom ? '&date_from=' + customDateFrom : ''}${customDateTo ? '&date_to=' + customDateTo : ''}`),
    ]);
    renderCards(latest, deltas, status);
    updateLastUpdateLabel(status);
    renderFeed(comments);
}

function updateLastUpdateLabel(status) {
    const el = document.getElementById('lastUpdate');
    if (!status.length) { el.textContent = ''; return; }
    const times = status.filter(s => s.last_success_at).map(s => new Date(s.last_success_at).getTime());
    if (!times.length) { el.textContent = 'Нет данных'; return; }
    const latest = new Date(Math.max(...times));
    el.textContent = `Обновлено: ${timeAgo(latest.toISOString())}`;
}

function renderCards(latest, deltas, status) {
    const container = document.getElementById('cardsContainer');

    if (!latest.length) {
        container.innerHTML = `
            <div class="empty-state">
                <p>Нет аккаунтов</p>
                <p style="color:var(--text-muted);margin-top:8px;font-size:14px">
                    Добавь первый: <code>python cli.py add youtube &lt;username&gt;</code>
                </p>
            </div>`;
        return;
    }

    const order = { youtube: 0, tiktok: 1, instagram: 2 };
    latest.sort((a, b) => (order[a.platform] ?? 9) - (order[b.platform] ?? 9));

    // Destroy old charts
    for (const key of Object.keys(chartInstances)) {
        chartInstances[key].destroy();
    }
    chartInstances = {};

    container.innerHTML = '';

    for (const item of latest) {
        const delta = deltas.find(d => d.account_id === item.account_id) || {};
        const st = status.find(s => s.account_id === item.account_id) || {};

        const card = document.createElement('div');
        card.className = 'card';
        card.dataset.accountId = item.account_id;

        const fDelta = delta.followers_delta;
        const fPct = delta.followers_delta_pct;
        let deltaClass = 'neutral';
        let deltaText = 'нет данных за период';
        if (fDelta != null) {
            deltaClass = fDelta >= 0 ? 'positive' : 'negative';
            const sign = fDelta >= 0 ? '+' : '';
            const pctStr = fPct != null ? ` (${sign}${fPct}%)` : '';
            deltaText = `${sign}${fmt(fDelta)} подписчиков за ${getPeriodLabel()}${pctStr}`;
        }

        const aid = item.account_id;

        card.innerHTML = `
            <div class="card-header">
                <div class="platform-icon ${item.platform}">${PLATFORM_ICONS[item.platform] || ''}</div>
                <div class="card-title">
                    ${item.display_name || item.username}
                    <span>@${item.username}</span>
                </div>
                <div class="health-dot ${st.is_healthy ? 'healthy' : 'unhealthy'}"
                     title="${st.is_healthy ? 'Сбор работает' : (st.last_error || 'Нет данных')}"></div>
            </div>
            <div class="metric-main">
                <div class="number">${fmt(item.followers)}</div>
                <div class="label">подписчиков</div>
            </div>
            <div class="delta ${deltaClass}">${deltaText}</div>

            <div class="charts-grid">
                <div class="chart-block">
                    <div class="chart-block-header">
                        <div>
                            <div class="chart-block-value">${fmt(item.followers)}</div>
                            <div class="chart-block-label">Подписчики</div>
                        </div>
                        ${fmtDeltaBadge(delta.followers_delta)}
                    </div>
                    <div class="chart-area"><canvas id="chart-followers-${aid}"></canvas></div>
                </div>
                <div class="chart-block">
                    <div class="chart-block-header">
                        <div>
                            <div class="chart-block-value">${fmt(item.views_total)}</div>
                            <div class="chart-block-label">Просмотры</div>
                        </div>
                        ${fmtDeltaBadge(delta.views_delta)}
                    </div>
                    <div class="chart-area"><canvas id="chart-views-${aid}"></canvas></div>
                </div>
                <div class="chart-block">
                    <div class="chart-block-header">
                        <div>
                            <div class="chart-block-value">${fmt(item.likes_total)}</div>
                            <div class="chart-block-label">Лайки</div>
                        </div>
                    </div>
                    <div class="chart-area"><canvas id="chart-likes-${aid}"></canvas></div>
                </div>
                <div class="chart-block">
                    <div class="chart-block-header">
                        <div>
                            <div class="chart-block-value">${item.posts_count ?? '—'}</div>
                            <div class="chart-block-label">Видео</div>
                        </div>
                    </div>
                    <div class="chart-area"><canvas id="chart-posts-${aid}"></canvas></div>
                </div>
            </div>
        `;

        card.addEventListener('click', () => loadVideos(item.account_id, item.display_name || item.username));
        container.appendChild(card);

        loadAllCharts(item.account_id);
    }
}

function fmtDeltaBadge(delta) {
    if (delta == null) return '';
    const cls = delta >= 0 ? 'positive' : 'negative';
    const sign = delta >= 0 ? '+' : '';
    return `<span class="chart-block-delta ${cls}">${sign}${fmt(delta)}</span>`;
}

async function loadAllCharts(accountId) {
    const dp = buildDateParams();
    const history = await fetchJSON(`${API}/metrics/${accountId}/history?${dp}`);
    if (!history.length) return;

    const labels = history.map(h => {
        const d = new Date(h.captured_at);
        return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' });
    });

    const metrics = [
        { key: 'followers', field: 'followers', color: CHART_COLORS.followers },
        { key: 'views',     field: 'views_total', color: CHART_COLORS.views },
        { key: 'likes',     field: 'likes_total', color: CHART_COLORS.likes },
        { key: 'posts',     field: 'posts_count', color: CHART_COLORS.posts },
    ];

    for (const m of metrics) {
        const canvasId = `chart-${m.key}-${accountId}`;
        const canvas = document.getElementById(canvasId);
        if (!canvas) continue;

        const data = history.map(h => h[m.field]);
        if (data.every(v => v == null)) continue;

        const chartKey = canvasId;
        if (chartInstances[chartKey]) chartInstances[chartKey].destroy();

        const ctx = canvas.getContext('2d');
        const gradient = ctx.createLinearGradient(0, 0, 0, 80);
        gradient.addColorStop(0, m.color.bg);
        gradient.addColorStop(1, 'transparent');

        chartInstances[chartKey] = new Chart(ctx, {
            type: 'line',
            data: {
                labels,
                datasets: [{
                    data,
                    borderColor: m.color.line,
                    borderWidth: 2,
                    fill: true,
                    backgroundColor: gradient,
                    pointRadius: data.length < 15 ? 3 : 0,
                    pointBackgroundColor: m.color.line,
                    tension: 0.35,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => fmt(ctx.parsed.y),
                        }
                    }
                },
                scales: {
                    x: {
                        display: true,
                        ticks: { color: '#5a5e72', font: { size: 10 }, maxTicksLimit: 6 },
                        grid: { display: false },
                    },
                    y: {
                        display: true,
                        ticks: {
                            color: '#5a5e72',
                            font: { size: 10 },
                            maxTicksLimit: 4,
                            callback: (v) => fmt(v),
                        },
                        grid: { color: 'rgba(255,255,255,0.04)' },
                    },
                },
                interaction: { intersect: false, mode: 'index' },
            }
        });
    }
}

async function loadVideos(accountId, name) {
    const videos = await fetchJSON(`${API}/metrics/${accountId}/videos`);
    const section = document.getElementById('videosSection');
    const title = document.getElementById('videosTitle');
    const grid = document.getElementById('videosGrid');

    if (!videos.length) {
        section.classList.add('hidden');
        return;
    }

    title.textContent = `Видео — ${name}`;
    grid.innerHTML = '';

    for (const v of videos) {
        const card = document.createElement('div');
        card.className = 'video-card';

        let commentsHtml = '';
        if (v.comment_list && v.comment_list.length) {
            const items = v.comment_list.map(c => {
                const text = c.text.length > 120 ? c.text.slice(0, 117) + '...' : c.text;
                const likeStr = c.likes ? ` · ♥ ${c.likes}` : '';
                return `<div class="comment"><span class="author">@${c.author}</span>${likeStr}: ${text}</div>`;
            }).join('');
            commentsHtml = `<div class="video-comments">${items}</div>`;
        }

        card.innerHTML = `
            <div class="video-title">${v.title}</div>
            <div class="video-date">${formatDate(v.published_at)}</div>
            <div class="video-stats">
                <span class="vs"><strong>${fmt(v.views)}</strong> просм.</span>
                <span class="vs"><strong>${fmt(v.likes)}</strong> лайков</span>
                <span class="vs"><strong>${v.comments}</strong> комм.</span>
            </div>
            ${commentsHtml}
        `;
        grid.appendChild(card);
    }

    section.classList.remove('hidden');
    section.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// --- Comment feed ---
function renderFeed(comments) {
    const list = document.getElementById('feedList');
    const countEl = document.getElementById('feedCount');

    if (!comments.length) {
        const msg = isCustomDates()
            ? 'Нет комментариев за выбранный период'
            : 'Комментариев пока нет. Нажми «Собрать сейчас».';
        list.innerHTML = `<div class="empty-state"><p>${msg}</p></div>`;
        countEl.textContent = '';
        return;
    }

    countEl.textContent = `${comments.length} комментариев`;
    list.innerHTML = '';

    for (const c of comments) {
        const item = document.createElement('div');
        item.className = 'feed-item';

        const videoTag = c.video_title
            ? `<span class="feed-video-tag" title="${c.video_title}">${c.video_title}</span>`
            : '';

        const likesStr = c.likes > 0 ? `<div class="feed-likes">♥ ${c.likes}</div>` : '';

        item.innerHTML = `
            <div class="feed-timeline">
                <div class="feed-dot ${c.platform}"></div>
                <div class="feed-line"></div>
            </div>
            <div class="feed-content">
                <div class="feed-meta">
                    <span class="feed-author">@${c.author}</span>
                    ${videoTag}
                    <span class="feed-time">${timeAgo(c.published_at)}</span>
                </div>
                <div class="feed-text">${escapeHtml(c.text)}</div>
                ${likesStr}
            </div>
        `;
        list.appendChild(item);
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// --- Period switcher ---
document.querySelectorAll('.period-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
        customDateFrom = null;
        customDateTo = null;
        document.getElementById('dateFrom').value = '';
        document.getElementById('dateTo').value = '';
        document.querySelector('.date-range').classList.remove('active-dates');

        document.querySelector('.period-btn.active').classList.remove('active');
        btn.classList.add('active');
        currentDays = parseInt(btn.dataset.days);
        await init();
    });
});

// --- Date picker ---
document.getElementById('btnDateApply').addEventListener('click', async () => {
    const from = document.getElementById('dateFrom').value;
    const to = document.getElementById('dateTo').value;
    if (!from && !to) return;

    customDateFrom = from || null;
    customDateTo = to || null;
    document.querySelectorAll('.period-btn').forEach(b => b.classList.remove('active'));
    document.querySelector('.date-range').classList.add('active-dates');
    await init();
});

document.getElementById('btnDateClear').addEventListener('click', async () => {
    customDateFrom = null;
    customDateTo = null;
    document.getElementById('dateFrom').value = '';
    document.getElementById('dateTo').value = '';
    document.querySelector('.date-range').classList.remove('active-dates');
    const defaultBtn = document.querySelector('.period-btn[data-days="7"]');
    defaultBtn.classList.add('active');
    currentDays = 7;
    await init();
});

// --- Refresh ---
document.getElementById('btnRefresh').addEventListener('click', () => init());

// --- Collect now ---
document.getElementById('btnCollect').addEventListener('click', async () => {
    const textEl = document.getElementById('collectText');
    const spinnerEl = document.getElementById('collectSpinner');
    textEl.textContent = 'Сбор...';
    spinnerEl.classList.remove('hidden');

    try {
        await fetch(`${API}/metrics/collect`, { method: 'POST' });
        await init();
    } catch (e) {
        console.error('Collect failed:', e);
    } finally {
        textEl.textContent = 'Собрать сейчас';
        spinnerEl.classList.add('hidden');
    }
});

// --- Start ---
init();
