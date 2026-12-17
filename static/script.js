async function fetchJSON(url, opts) {
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || data.errors?.join('; ') || res.statusText);
    return data;
}

let lastClimate = null;
let targetsDirty = false;
let thresholdsDirty = false;

function renderClimate(d) {
    lastClimate = d;
    document.getElementById('temp').textContent =
        d.current_t != null ? d.current_t.toFixed(1) : '—';
    document.getElementById('hum').textContent =
        d.current_h != null ? d.current_h.toFixed(1) : '—';
    document.getElementById('mode').textContent =
        d.mode === 'auto' ? 'автоматический' : 'ручной';
    for (const [name, info] of Object.entries(d.loads)) {
        const stateEl = document.getElementById('load-' + name);
        if (stateEl) {
            stateEl.textContent = info.on ? 'ВКЛ' : 'ВЫКЛ';
            stateEl.classList.toggle('on', info.on);
        }
    }
    const isAuto = d.mode === 'auto';
    document.getElementById('thresholds-block').hidden = !isAuto;
    document.getElementById('targets-block').hidden = !isAuto;
    document.querySelectorAll('.load-btn').forEach(b => b.hidden = isAuto);
    if (!thresholdsDirty) {
        document.getElementById('tmin').value = d.thresholds.tmin;
        document.getElementById('tmax').value = d.thresholds.tmax;
        document.getElementById('hmin').value = d.thresholds.hmin;
        document.getElementById('hmax').value = d.thresholds.hmax;
    }
    if (!targetsDirty) {
        document.getElementById('target-t').value = d.target_t ?? '';
        document.getElementById('target-h').value = d.target_h ?? '';
    }
}

async function loadClimate() {
    try {
        const d = await fetchJSON('/api/climate');
        renderClimate(d);
    } catch (e) { console.error(e); }
}

['tmin', 'tmax', 'hmin', 'hmax'].forEach(id => {
    document.getElementById(id).addEventListener('input', () => { thresholdsDirty = true; });
});
['target-t', 'target-h'].forEach(id => {
    document.getElementById(id).addEventListener('input', () => { targetsDirty = true; });
});

document.querySelectorAll('.load-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
        const name = btn.dataset.load;
        if (!lastClimate) return;
        const cur = lastClimate.loads[name]?.on ?? false;
        try {
            await fetchJSON('/api/loads/' + name, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({on: !cur})
            });
            await loadClimate();
        } catch (e) { console.error(e); }
    });
});

document.getElementById('toggle-mode').addEventListener('click', async () => {
    try {
        const cur = await fetchJSON('/api/mode');
        const next = cur.mode === 'auto' ? 'manual' : 'auto';
        await fetchJSON('/api/mode', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({mode: next})
        });
        targetsDirty = false;
        thresholdsDirty = false;
        await loadClimate();
    } catch (e) { alert('Ошибка: ' + e.message); }
});

document.getElementById('thresholds-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const out = document.getElementById('thresholds-result');
    const payload = {
        tmin: document.getElementById('tmin').value,
        tmax: document.getElementById('tmax').value,
        hmin: document.getElementById('hmin').value,
        hmax: document.getElementById('hmax').value,
    };
    try {
        const d = await fetchJSON('/api/thresholds', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
        out.textContent = d.message;
        out.style.color = 'green';
        thresholdsDirty = false;
        await loadClimate();
    } catch (err) {
        out.textContent = err.message;
        out.style.color = 'crimson';
    }
});

document.getElementById('targets-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const out = document.getElementById('targets-result');
    const t = document.getElementById('target-t').value;
    const h = document.getElementById('target-h').value;
    const payload = {};
    if (t !== '') payload.target_t = parseFloat(t);
    if (h !== '') payload.target_h = parseFloat(h);
    try {
        await fetchJSON('/api/target', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
        out.textContent = 'Цели применены';
        out.style.color = 'green';
        targetsDirty = false;
        await loadClimate();
    } catch (err) {
        out.textContent = err.message;
        out.style.color = 'crimson';
    }
});

// ===== ЧАСТЬ СТУДЕНТА: НАЧАЛО =====
const trainBtn = document.getElementById('train-btn');
const trainErrorBtn = document.getElementById('train-error-btn');
const trainStatus = document.getElementById('train-status');
const logsThead = document.getElementById('logs-thead');
const logsTbody = document.getElementById('logs-tbody');

function setStatus(text, kind) {
    trainStatus.textContent = text;
    trainStatus.className = 'train-status' + (kind ? ' ' + kind : '');
}

function renderLogs(rows) {
    logsThead.innerHTML = '';
    logsTbody.innerHTML = '';

    if (!Array.isArray(rows) || rows.length === 0) {
        const tr = document.createElement('tr');
        const td = document.createElement('td');
        td.textContent = 'Записей в журнале пока нет';
        tr.appendChild(td);
        logsTbody.appendChild(tr);
        return;
    }

    const cols = Object.keys(rows[0]);
    const headRow = document.createElement('tr');
    cols.forEach(col => {
        const th = document.createElement('th');
        th.textContent = col;
        headRow.appendChild(th);
    });
    logsThead.appendChild(headRow);

    rows.forEach(row => {
        const tr = document.createElement('tr');
        cols.forEach(col => {
            const td = document.createElement('td');
            const val = row[col];
            td.textContent = val == null ? '—' : String(val);
            if (col.toLowerCase().includes('status') && val != null) {
                const text = String(val).toLowerCase();
                td.classList.add(text.startsWith('error') ? 'status-err' : 'status-ok');
            }
            tr.appendChild(td);
        });
        logsTbody.appendChild(tr);
    });
}

async function loadLogs() {
    try {
        const rows = await fetchJSON('/api/training_logs');
        renderLogs(rows);
    } catch (err) {
        setStatus('Не удалось загрузить журнал: ' + err.message, 'error');
    }
}

async function runTraining(simulateError = false) {
    trainBtn.disabled = true;
    trainErrorBtn.disabled = true;
    setStatus('Идёт дообучение модели...', 'pending');
    try {
        const d = await fetchJSON('/api/train', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ simulate_error: simulateError })
        });
        setStatus(
            `Готово: версия ${d.version}, добавлено ${d.added_rows} строк (всего ${d.total_rows}), inertia=${d.inertia}, silhouette=${d.silhouette}`,
            'ok'
        );
    } catch (err) {
        setStatus('Ошибка обучения: ' + err.message, 'error');
    } finally {
        await loadLogs();
        trainBtn.disabled = false;
        trainErrorBtn.disabled = false;
    }
}

trainBtn.addEventListener('click', () => runTraining(false));
trainErrorBtn.addEventListener('click', () => runTraining(true));

loadLogs();
// ===== ЧАСТЬ СТУДЕНТА: КОНЕЦ =====

loadClimate();
setInterval(loadClimate, 500);