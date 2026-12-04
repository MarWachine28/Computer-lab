lucide.createIcons();

// --- STATE ---
const PAGE_TITLES = {
    1: "HOME PAGE (OVERVIEW)",
    2: "PERFORMANCE",
    3: "NETWORK",
    4: "SYSTEM HEALTH"
};

const state = {
    currentPage: 1,
    controlsMode: false,
    volume: 68,
    muted: false,
    playing: false,
    knobAngle: 0,
    uptimeSec: 4 * 86400 + 18 * 3600 + 52 * 60 + 9,
    history: {
        cpu: Array.from({ length: 24 }, () => 22 + Math.random() * 14),
        dl: Array.from({ length: 24 }, () => 10 + Math.random() * 8),
        ul: Array.from({ length: 24 }, () => 2 + Math.random() * 3),
        read: Array.from({ length: 24 }, () => 90 + Math.random() * 60),
        write: Array.from({ length: 24 }, () => 40 + Math.random() * 40),
        rx: Array.from({ length: 24 }, (_, i) => 40 + i * 0.35),
        tx: Array.from({ length: 24 }, (_, i) => 9 + i * 0.08)
    }
};

// --- RAM SEGMENTED BARS INIT ---
const ramBarsContainer = document.getElementById('p1-ram-bars');
for (let i = 0; i < 12; i++) {
    const bar = document.createElement('span');
    bar.className = 'w-1 rounded-xs transition-all duration-200 ' + (
        i < 7 ? 'bg-cyanGlow shadow-[0_0_6px_#00f0ff]' : 'bg-slate-800'
    );
    bar.style.height = `${8 + (i % 4) * 2}px`;
    ramBarsContainer.appendChild(bar);
}

// --- LOGGING & TOAST ---
let toastTimer = null;

function showToast(msg) {
    const toast = document.getElementById('hudToast');
    document.getElementById('hudToastText').textContent = msg;
    toast.classList.remove('opacity-0', '-translate-y-2');
    toast.classList.add('opacity-100', 'translate-y-0');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
        toast.classList.remove('opacity-100', 'translate-y-0');
        toast.classList.add('opacity-0', '-translate-y-2');
    }, 1800);
}

function appendLog(msg, colorClass = 'text-slate-300') {
    const list = document.getElementById('actionLogList');
    const now = new Date().toLocaleTimeString([], { hour12: false });
    const line = document.createElement('div');
    line.className = colorClass;
    line.textContent = `[${now}] ${msg}`;
    list.prepend(line);
    while (list.children.length > 25) {
        list.removeChild(list.lastChild);
    }
}

// --- BACKEND API BRIDGE ---
// Command names must match COMMANDS in pc_monitor.py:
// VOL_UP, VOL_DOWN, MUTE, NEXT, PREV, PLAY_PAUSE, STOP, SNAPSHOT, SAVE, LOCK
async function sendCommandToBackend(command) {
    appendLog(`CMD -> ${command}`, 'text-amberGlow');
    try {
        const res = await fetch('/api/command', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ command })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || data.ok === false) {
            appendLog(`FAILED: ${command}`, 'text-roseGlow');
        }
    } catch (_) {
        // Standalone UI preview fallback (no Flask backend)
    }
}

// --- PAGE & MODE NAVIGATION ---
function setPage(pageNum) {
    if (pageNum < 1) pageNum = 4;
    if (pageNum > 4) pageNum = 1;
    state.currentPage = pageNum;

    document.getElementById('pageNumberBadge').textContent = pageNum;
    document.getElementById('pageTitle').textContent = PAGE_TITLES[pageNum];

    document.querySelectorAll('.page-view').forEach((el, idx) => {
        const active = idx + 1 === pageNum;
        el.classList.toggle('opacity-100', active);
        el.classList.toggle('translate-x-0', active);
        el.classList.toggle('opacity-0', !active);
        el.classList.toggle('translate-x-8', !active);
        el.classList.toggle('pointer-events-none', !active);
    });

    document.querySelectorAll('.page-dot').forEach((dot, idx) => {
        const active = idx + 1 === pageNum;
        dot.className = active
            ? 'page-dot w-5 h-1.5 rounded-full bg-cyanGlow shadow-[0_0_8px_#00f0ff] transition-all cursor-pointer'
            : 'page-dot w-2 h-1.5 rounded-full bg-slate-700 hover:bg-slate-500 transition-all cursor-pointer';
    });
}

function setControlsMode(enabled) {
    state.controlsMode = enabled;
    const overlay = document.getElementById('pcControlsOverlay');
    const modeTag = document.getElementById('encoderModeTag');
    const footerHint = document.getElementById('footerHint');
    const indicator = document.getElementById('knobIndicator');

    overlay.classList.toggle('opacity-100', enabled);
    overlay.classList.toggle('scale-100', enabled);
    overlay.classList.toggle('pointer-events-none', !enabled);
    overlay.classList.toggle('opacity-0', !enabled);
    overlay.classList.toggle('scale-95', !enabled);

    if (enabled) {
        modeTag.textContent = 'VOLUME ENCODER';
        modeTag.className = 'px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/40 text-amberGlow text-[10px]';
        footerHint.textContent = 'ROTATE: VOLUME | CLICK: MUTE';
        indicator.className = 'absolute top-2.5 w-1.5 h-4 rounded-full bg-amberGlow shadow-[0_0_10px_#f59e0b]';
        showToast('PC CONTROLS ACTIVE');
    } else {
        modeTag.textContent = 'NAVIGATE PAGES';
        modeTag.className = 'px-2 py-0.5 rounded bg-cyan-500/15 border border-cyan-500/40 text-cyanGlow text-[10px]';
        footerHint.textContent = 'ROTATE KNOB: SWITCH PAGE';
        indicator.className = 'absolute top-2.5 w-1.5 h-4 rounded-full bg-cyanGlow shadow-[0_0_10px_#00f0ff]';
        showToast('TELEMETRY VIEW');
    }
}

function updateVolumeUI() {
    const pct = state.muted ? 0 : state.volume;
    document.getElementById('volumeValueText').textContent = state.muted ? 'MUTED' : `${state.volume}%`;
    document.getElementById('volumeBarFill').style.width = `${pct}%`;
    document.getElementById('muteStatusBadge').classList.toggle('hidden', !state.muted);
}

function handleKnobStep(dir) {
    state.knobAngle = (state.knobAngle + dir * 24) % 360;
    document.getElementById('rotaryKnobCap').style.transform = `rotate(${state.knobAngle}deg)`;
    document.getElementById('knobAngleReadout').textContent = `${((state.knobAngle % 360) + 360) % 360}°`;

    if (state.controlsMode) {
        state.muted = false;
        state.volume = Math.max(0, Math.min(100, state.volume + dir * 4));
        updateVolumeUI();
        sendCommandToBackend(dir > 0 ? 'VOL_UP' : 'VOL_DOWN');
    } else {
        setPage(state.currentPage + dir);
        appendLog(`PAGE -> ${state.currentPage} (${PAGE_TITLES[state.currentPage]})`, 'text-cyanGlow');
    }
}

function handleKnobClick() {
    if (state.controlsMode) {
        state.muted = !state.muted;
        updateVolumeUI();
        showToast(state.muted ? 'AUDIO MUTED' : 'AUDIO UNMUTED');
        sendCommandToBackend('MUTE');
    } else {
        setPage(state.currentPage + 1);
    }
}

// --- ROTARY KNOB INTERACTION (DRAG, WHEEL, HOLD) ---
const knobOuter = document.getElementById('rotaryKnobOuter');
const holdRing = document.getElementById('holdProgressRing');
const CIRCUMFERENCE = 565.48;

let isDragging = false;
let lastAngle = null;
let accumAngle = 0;
let holdInterval = null;
let holdProgress = 0;
let didHoldToggle = false;

function getPointerAngle(e) {
    const rect = knobOuter.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    return Math.atan2(clientY - cy, clientX - cx) * (180 / Math.PI);
}

function startHoldTimer() {
    holdProgress = 0;
    didHoldToggle = false;
    clearInterval(holdInterval);
    holdInterval = setInterval(() => {
        holdProgress += 5;
        const offset = CIRCUMFERENCE - (holdProgress / 100) * CIRCUMFERENCE;
        holdRing.style.strokeDashoffset = offset;
        if (holdProgress >= 100) {
            clearInterval(holdInterval);
            holdRing.style.strokeDashoffset = CIRCUMFERENCE;
            didHoldToggle = true;
            setControlsMode(!state.controlsMode);
        }
    }, 30);
}

function cancelHoldTimer() {
    clearInterval(holdInterval);
    holdRing.style.strokeDashoffset = CIRCUMFERENCE;
}

knobOuter.addEventListener('pointerdown', (e) => {
    isDragging = true;
    lastAngle = getPointerAngle(e);
    accumAngle = 0;
    document.getElementById('rotaryKnobCap').classList.add('pressed');
    startHoldTimer();
});

window.addEventListener('pointermove', (e) => {
    if (!isDragging) return;
    const currentAngle = getPointerAngle(e);
    let delta = currentAngle - lastAngle;
    if (delta > 180) delta -= 360;
    if (delta < -180) delta += 360;
    lastAngle = currentAngle;
    accumAngle += delta;

    if (Math.abs(accumAngle) >= 18) {
        cancelHoldTimer();
        const steps = Math.trunc(accumAngle / 18);
        accumAngle -= steps * 18;
        handleKnobStep(steps > 0 ? 1 : -1);
    }
});

window.addEventListener('pointerup', () => {
    if (!isDragging) return;
    isDragging = false;
    document.getElementById('rotaryKnobCap').classList.remove('pressed');
    const wasShortClick = holdProgress < 35 && !didHoldToggle;
    cancelHoldTimer();
    if (wasShortClick) handleKnobClick();
});

knobOuter.addEventListener('wheel', (e) => {
    e.preventDefault();
    handleKnobStep(e.deltaY > 0 ? 1 : -1);
}, { passive: false });

document.getElementById('knobLeftBtn').addEventListener('click', () => handleKnobStep(-1));
document.getElementById('knobRightBtn').addEventListener('click', () => handleKnobStep(1));
document.getElementById('knobPressBtn').addEventListener('click', () => handleKnobClick());
document.getElementById('quickToggleControlsBtn').addEventListener('click', () => setControlsMode(!state.controlsMode));
document.getElementById('closeControlsBtn').addEventListener('click', () => setControlsMode(false));

document.querySelectorAll('.page-dot').forEach(dot => {
    dot.addEventListener('click', () => setPage(Number(dot.dataset.page)));
});

document.querySelectorAll('.media-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const cmd = btn.dataset.media;
        if (cmd === 'PLAY_PAUSE') {
            state.playing = !state.playing;
            document.getElementById('playPauseText').textContent = state.playing ? 'Pause' : 'Play';
            document.getElementById('mediaStatusLabel').textContent = state.playing
                ? 'PLAYING // SYNTHWAVE.FLAC'
                : 'PAUSED // SYNTHWAVE.FLAC';
        } else if (cmd === 'STOP') {
            state.playing = false;
            document.getElementById('playPauseText').textContent = 'Play';
            document.getElementById('mediaStatusLabel').textContent = 'STOPPED // IDLE';
        }
        showToast(`MEDIA: ${cmd}`);
        sendCommandToBackend(cmd);
    });
});

document.getElementById('snapshotBtn').addEventListener('click', () => {
    const flash = document.getElementById('snapshotFlash');
    flash.classList.remove('flash-active');
    void flash.offsetWidth;
    flash.classList.add('flash-active');
    showToast('SCREENSHOT CAPTURED');
    sendCommandToBackend('SNAPSHOT');
});

document.getElementById('lockPcBtn').addEventListener('click', () => {
    document.getElementById('lockScreenOverlay').classList.remove('hidden');
    sendCommandToBackend('LOCK');
});

document.getElementById('savePcBtn').addEventListener('click', () => {
    showToast('SENT SAVE (CTRL + S');
    sendCommandToBackend('SAVE');
});

document.getElementById('unlockPcBtn').addEventListener('click', () => {
    document.getElementById('lockScreenOverlay').classList.add('hidden');
    showToast('SESSION UNLOCKED');
});

// --- SPARKLINE & WAVEFORM RENDERERS ---
function drawSparkline(canvasId, data, strokeColor, fillColor) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const min = Math.min(...data) * 0.85;
    const max = Math.max(...data) * 1.1 || 1;
    const stepX = w / (data.length - 1);

    ctx.beginPath();
    data.forEach((val, i) => {
        const x = i * stepX;
        const y = h - ((val - min) / (max - min)) * (h - 4) - 2;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = strokeColor;
    ctx.lineWidth = 1.75;
    ctx.stroke();

    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    ctx.fillStyle = fillColor;
    ctx.fill();
}

function renderAllCharts() {
    drawSparkline('spark-p1-cpu', state.history.cpu, '#00f0ff', 'rgba(0, 240, 255, 0.14)');
    drawSparkline('spark-p1-dl', state.history.dl, '#f59e0b', 'rgba(245, 158, 11, 0.14)');
    drawSparkline('spark-p1-ul', state.history.ul, '#f59e0b', 'rgba(245, 158, 11, 0.14)');
    drawSparkline('spark-p2-read', state.history.read, '#00f0ff', 'rgba(0, 240, 255, 0.14)');
    drawSparkline('spark-p2-write', state.history.write, '#10b981', 'rgba(16, 185, 129, 0.14)');
    drawSparkline('spark-p3-dl', state.history.dl, '#f59e0b', 'rgba(245, 158, 11, 0.16)');
    drawSparkline('spark-p3-ul', state.history.ul, '#f59e0b', 'rgba(245, 158, 11, 0.16)');
    drawSparkline('spark-p3-rx', state.history.rx, '#00f0ff', 'rgba(0, 240, 255, 0.14)');
    drawSparkline('spark-p3-tx', state.history.tx, '#00f0ff', 'rgba(0, 240, 255, 0.14)');
    drawSparkline('perfAreaCanvas', state.history.cpu, '#00f0ff', 'rgba(0, 240, 255, 0.18)');
}

function formatUptime(sec) {
    const d = String(Math.floor(sec / 86400)).padStart(2, '0');
    const h = String(Math.floor((sec % 86400) / 3600)).padStart(2, '0');
    const m = String(Math.floor((sec % 3600) / 60)).padStart(2, '0');
    const s = String(Math.floor(sec % 60)).padStart(2, '0');
    return `${d}:${h}:${m}:${s}`;
}

function pushMetric(arr, val) {
    arr.push(val);
    if (arr.length > 24) arr.shift();
}

// "14.8MB/s" -> 14.8 (MB/s). Also handles B, KB, GB, TB.
function parseRateMB(str) {
    const match = /([\d.]+)\s*([KMGT]?B)/i.exec(str || '');
    if (!match) return 0;
    const mult = { B: 1 / 1048576, KB: 1 / 1024, MB: 1, GB: 1024, TB: 1048576 };
    return parseFloat(match[1]) * (mult[match[2].toUpperCase()] ?? 1);
}

// "14.8MB/s" -> "14.8 MB/s"
function spaced(str) {
    return (str || '0 B').replace(/(\d)([A-Za-z])/, '$1 $2');
}

// --- LIVE POLLING WITH GRACEFUL SIMULATION FALLBACK ---
async function updateTelemetry() {
    state.uptimeSec += 1;
    document.getElementById('p1-uptime-val').textContent = formatUptime(state.uptimeSec);

    try {
        const res = await fetch('/api/status');
        if (!res.ok) throw new Error('Offline');
        const data = await res.json();
        const m = data.metrics || {};
        const $ = (id) => document.getElementById(id);

        // Link status: Flask is up; serial_connected says whether the ESP32 sim is attached
        $('hostDot').className = 'w-1.5 h-1.5 rounded-full ' + (m.serial_connected ? 'bg-emerald-400' : 'bg-amber-400');
        $('hostStatusText').textContent = m.serial_connected ? 'LINK: ESP32 + HOST' : 'HOST: ONLINE / NO ESP32';

        const cpu = Number(m.cpu) || 0;
        const ramPct = Number(m.ram) || 0;
        const dl = parseRateMB(m.net_down);
        const ul = parseRateMB(m.net_up);
        const rd = parseRateMB(m.disk_read_speed);
        const wr = parseRateMB(m.disk_write_speed);
        const rx = parseRateMB(m.net_total_rx);
        const tx = parseRateMB(m.net_total_tx);

        // Page 1
        $('p1-cpu-val').textContent = `${cpu.toFixed(1)}%`;
        $('p1-ram-val').textContent = `${Number(m.ram_used_gb || 0).toFixed(1)} GB`;
        $('p1-dl-val').textContent = spaced(m.net_down);
        $('p1-ul-val').textContent = spaced(m.net_up);
        if (m.uptime) $('p1-uptime-val').textContent = m.uptime;
        const lit = Math.round((ramPct / 100) * ramBarsContainer.children.length);
        [...ramBarsContainer.children].forEach((bar, i) => {
            bar.className = 'w-1 rounded-xs transition-all duration-200 ' +
                (i < lit ? 'bg-cyanGlow shadow-[0_0_6px_#00f0ff]' : 'bg-slate-800');
        });

        // Page 2
        $('p2-freq-val').textContent = `${Number(m.cpu_ghz || 0).toFixed(2)} GHz`;
        $('p2-read-val').textContent = spaced(m.disk_read_speed);
        $('p2-write-val').textContent = spaced(m.disk_write_speed);

        // Page 3
        $('p3-dl-val').textContent = spaced(m.net_down);
        $('p3-ul-val').textContent = spaced(m.net_up);
        $('p3-rx-val').textContent = spaced(m.net_total_rx);
        $('p3-tx-val').textContent = spaced(m.net_total_tx);

        // Page 4 (backend only reports the single top process per category)
        $('p4-cpu-name1').textContent = `1. ${m.top_cpu_name || 'N/A'}`;
        $('p4-cpu-proc1').textContent = `${Number(m.top_cpu_percent || 0).toFixed(1)}%`;
        $('p4-cpu-name2').textContent = '2. --';
        $('p4-cpu-proc2').textContent = '';
        $('p4-ram-name1').textContent = `1. ${m.top_ram_name || 'N/A'}`;
        $('p4-ram-proc1').textContent = `${Number(m.top_ram_mb || 0).toFixed(0)} MB`;
        $('p4-ram-name2').textContent = '2. --';
        $('p4-ram-proc2').textContent = '';
        $('p4-health-text').textContent = `${m.health || 'LOW'} LOAD`;
        $('p4-health-bar').style.width = `${Math.max(cpu, ramPct)}%`;

        if(!state.rxSeeded){
            state.history.rx.fill(rx);
            state.history.tx.fill(tx);
            state.rxSeeded = true;
        }
        pushMetric(state.history.cpu, cpu);
        pushMetric(state.history.dl, dl);
        pushMetric(state.history.ul, ul);
        pushMetric(state.history.read, rd);
        pushMetric(state.history.write, wr);
        pushMetric(state.history.rx, rx);
        pushMetric(state.history.tx, tx);
    } catch (_) {
        document.getElementById('hostDot').className = 'w-1.5 h-1.5 rounded-full bg-amber-400';
        document.getElementById('hostStatusText').textContent = 'UI PREVIEW MODE';

        const cpu = +(18 + Math.random() * 22).toFixed(1);
        const dl = +(8 + Math.random() * 14).toFixed(1);
        const ul = +(1.5 + Math.random() * 4.5).toFixed(2);
        const read = +(60 + Math.random() * 110).toFixed(0);
        const write = +(30 + Math.random() * 65).toFixed(1);

        document.getElementById('p1-cpu-val').textContent = `${cpu}%`;
        document.getElementById('p1-dl-val').textContent = `${dl} MB/s`;
        document.getElementById('p1-ul-val').textContent = `${ul} MB/s`;
        document.getElementById('p3-dl-val').textContent = `${dl} MB/s`;
        document.getElementById('p3-ul-val').textContent = `${ul} MB/s`;
        document.getElementById('p2-read-val').textContent = `${read} MB/s`;
        document.getElementById('p2-write-val').textContent = `${write} MB/s`;

        pushMetric(state.history.cpu, cpu);
        pushMetric(state.history.dl, dl);
        pushMetric(state.history.ul, ul);
        pushMetric(state.history.read, Number(read));
        pushMetric(state.history.write, Number(write));
    }

    renderAllCharts();
}

renderAllCharts();
setInterval(updateTelemetry, 1000);