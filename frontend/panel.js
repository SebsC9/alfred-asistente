// La pantalla: el dial con los signos vitales de la PC y los datos del costado.

const COLORS = { ice: '#c9f0ff', cyan: '#35b8e8', brass: '#e8ae4c', alert: '#ff6b57', track: '#12303f', muted: '#7fa3b3' };
const STATE_COLOR = { idle: COLORS.muted, listening: COLORS.cyan, thinking: COLORS.brass, speaking: COLORS.ice };
// Se anima siempre, aunque Windows tenga apagados los "efectos de animación":
// respetar ese ajuste dejaba el dial a un cuadro por segundo y parecía trabado.

const dial = document.getElementById('dial');
const pen = dial.getContext('2d');

// Cada anillo: valor real (target) y valor dibujado (shown), que lo sigue suave.
const rings = ['Procesador', 'Memoria', 'Placa de video', 'Memoria de video'].map(name => ({ name, target: 0, shown: 0, text: '–' }));
let cores = [];
let voiceAnalyser = null;    // lo conecta main.js para que el centro siga la voz
const wave = new Uint8Array(64);

// elapsed: segundos desde el cuadro anterior, para que se mueva igual en
// pantallas de 60 o de 200 cuadros por segundo.
function drawDial(ms, elapsed = 0) {
    const follow = 1 - Math.exp(-elapsed * 3);
    const size = dial.clientWidth;
    const scale = window.devicePixelRatio || 1;
    if (dial.width !== Math.round(size * scale)) dial.width = dial.height = Math.round(size * scale);
    pen.setTransform(scale, 0, 0, scale, 0, 0);
    pen.clearRect(0, 0, size, size);
    pen.translate(size / 2, size / 2);
    const R = size / 2;
    const state = dial.parentElement.className;
    const color = STATE_COLOR[state] || COLORS.muted;
    const t = ms / 1000;

    // Borde: 60 marcas que se van encendiendo con los segundos.
    const second = new Date().getSeconds();
    for (let i = 0; i < 60; i++) {
        const a = i * Math.PI / 30 - Math.PI / 2;
        const long = i % 5 === 0;
        pen.strokeStyle = i <= second ? COLORS.cyan : COLORS.track;
        pen.lineWidth = long ? 2 : 1;
        pen.beginPath();
        pen.moveTo(Math.cos(a) * R * (long ? 0.94 : 0.96), Math.sin(a) * R * (long ? 0.94 : 0.96));
        pen.lineTo(Math.cos(a) * R * 0.985, Math.sin(a) * R * 0.985);
        pen.stroke();
    }

    // Anillos: tres cuartos de vuelta, con su nombre en el hueco de abajo.
    const from = Math.PI * 0.75, sweep = Math.PI * 1.5;
    pen.font = `${Math.max(10, size * 0.023)}px Bahnschrift, "Segoe UI", sans-serif`;
    pen.textBaseline = 'middle';
    rings.forEach((ring, i) => {
        ring.shown += (ring.target - ring.shown) * follow;
        const r = R * (0.87 - i * 0.082);
        const high = ring.target >= 90;
        pen.lineWidth = R * 0.034;
        pen.strokeStyle = COLORS.track;
        pen.beginPath(); pen.arc(0, 0, r, from, from + sweep); pen.stroke();
        pen.strokeStyle = high ? COLORS.alert : COLORS.cyan;
        pen.globalAlpha = high ? 1 : 1 - i * 0.16;
        pen.beginPath(); pen.arc(0, 0, r, from, from + sweep * Math.min(ring.shown, 100) / 100); pen.stroke();
        pen.globalAlpha = 1;
        const x = Math.cos(from) * r, y = Math.sin(from) * r + R * 0.012;
        pen.fillStyle = COLORS.muted; pen.textAlign = 'left';
        pen.fillText(ring.name, x + R * 0.05, y);
        pen.fillStyle = high ? COLORS.alert : COLORS.ice; pen.textAlign = 'right';
        pen.fillText(ring.text, -x - R * 0.05, y);
    });

    // Una barra por cada hilo del procesador.
    cores.forEach((core, i) => {
        core.shown += (core.target - core.shown) * follow;
        const a = from + sweep * (i + 0.5) / cores.length;
        const inner = R * 0.47, length = R * (0.012 + 0.07 * core.shown / 100);
        pen.strokeStyle = COLORS.muted;
        pen.lineWidth = R * 0.02;
        pen.beginPath();
        pen.moveTo(Math.cos(a) * inner, Math.sin(a) * inner);
        pen.lineTo(Math.cos(a) * (inner + length), Math.sin(a) * (inner + length));
        pen.stroke();
    });

    // Núcleo: un contorno que late, o que sigue la voz cuando Alfred habla.
    const speaking = state === 'speaking' && voiceAnalyser;
    if (speaking) voiceAnalyser.getByteFrequencyData(wave);
    const core = R * 0.3, points = 96;
    const glow = pen.createRadialGradient(0, 0, 0, 0, 0, core * 1.35);
    glow.addColorStop(0, color + '55'); glow.addColorStop(0.7, color + '18'); glow.addColorStop(1, color + '00');
    pen.fillStyle = glow;
    pen.beginPath(); pen.arc(0, 0, core * 1.35, 0, Math.PI * 2); pen.fill();
    for (let layer = 0; layer < 3; layer++) {
        pen.beginPath();
        for (let i = 0; i <= points; i++) {
            const a = i / points * Math.PI * 2;
            const band = Math.abs((i % points) - points / 2) / (points / 2);   // espejado: cierra sin salto
            let push;
            if (speaking) push = wave[Math.floor(band * 28) + 1] / 255 * 0.36;
            else if (state === 'thinking') push = 0.07 * Math.sin(a * 6 + t * 5 + layer);
            else push = (state === 'listening' ? 0.045 : 0.02) * Math.sin(a * 3 + t * 1.4 + layer * 2);
            const r = core * (0.72 + layer * 0.11 + push);
            pen.lineTo(Math.cos(a) * r, Math.sin(a) * r);
        }
        pen.strokeStyle = color;
        pen.globalAlpha = 0.9 - layer * 0.28;
        pen.lineWidth = 2;
        pen.stroke();
    }
    pen.globalAlpha = 1;
}

let lastFrame = 0;
function frame(ms) {
    // Hasta unos 100 cuadros por segundo.
    const passed = ms - lastFrame;
    if (passed >= 9) { lastFrame = ms; drawDial(ms, Math.min(passed, 250) / 1000); }
    requestAnimationFrame(frame);   // Chrome lo frena solo si la pestaña no se ve
}
requestAnimationFrame(frame);

// ---------- Textos ----------

const number = (n, digits = 0) => n.toLocaleString('es-AR', { minimumFractionDigits: digits, maximumFractionDigits: digits });

function fillList(id, rows) {
    const list = document.getElementById(id);
    list.replaceChildren(...rows.flatMap(([name, value, alert]) => {
        const dt = document.createElement('dt'), dd = document.createElement('dd');
        dt.textContent = name;
        dd.textContent = value;
        if (alert) dd.className = 'alert';
        return [dt, dd];
    }));
}

function speed(bytes) {
    return bytes >= 1048576 ? `${number(bytes / 1048576, 1)} MB/s` : `${number(bytes / 1024)} KB/s`;
}

function duration(seconds) {
    const h = Math.floor(seconds / 3600), d = Math.floor(h / 24);
    return d ? `${d} d ${h % 24} h` : `${h} h ${Math.floor(seconds % 3600 / 60)} min`;
}

function setRing(i, value, text) {
    rings[i].target = value;
    rings[i].text = text;
}

function showStats(s) {
    showRoutines(s.routines);
    setRing(0, s.cpu, `${number(s.cpu)} %`);
    setRing(1, s.ram.used / s.ram.total * 100, `${number(s.ram.used, 1)} de ${number(s.ram.total)} GB`);
    if (cores.length !== s.cores.length) cores = s.cores.map(() => ({ target: 0, shown: 0 }));
    s.cores.forEach((v, i) => { cores[i].target = v; });

    if (s.gpu) {
        setRing(2, s.gpu.load, `${number(s.gpu.load)} %`);
        setRing(3, s.gpu.used / s.gpu.total * 100, `${number(s.gpu.used, 1)} de ${number(s.gpu.total)} GB`);
        document.getElementById('gpu-temp').textContent = `${number(s.gpu.temp)} °C`;
        document.getElementById('gpu-detail').textContent = `${s.gpu.name}, ${number(s.gpu.watts)} W`;
    } else {
        setRing(2, 0, '–'); setRing(3, 0, '–');
        document.getElementById('gpu-temp').textContent = '–';
        document.getElementById('gpu-detail').textContent = 'Sin datos de la placa';
    }
    fillList('programs', s.top.map(p => [p.name, `${number(p.gb, 1)} GB`]));
    fillList('disks', s.disks.map(d => [`Disco ${d.name}`, `${number(d.free)} de ${number(d.total)} GB`, d.free / d.total < 0.1]));
    fillList('network', [['Bajada', speed(s.net.down)], ['Subida', speed(s.net.up)]]);
    fillList('self', [
        ['Voz', { lista: 'Lista', cargando: 'Preparándose', cerrada: 'Abra VoiceStudio' }[s.voice], s.voice === 'cerrada'],
        ['Chrome', s.chrome ? 'Conectado' : 'Sin conectar'],
        ['Recuerdos', number(s.memories)],
        ['Rutinas', number(s.routines.length)],
        ['Proyectos', number(s.projects)],
        ['PC encendida hace', duration(s.uptime)],
    ]);
}

function tick() {
    const now = new Date();
    document.getElementById('clock').textContent = now.toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit', hour12: false });
    const date = now.toLocaleDateString('es-AR', { weekday: 'long', day: 'numeric', month: 'long' });
    document.getElementById('date').textContent = date[0].toUpperCase() + date.slice(1);
}
tick();
setInterval(tick, 1000);
