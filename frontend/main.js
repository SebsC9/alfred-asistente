// Alfred: la página. Escucha con el micrófono, manda el texto y reproduce la voz.
const orb = document.getElementById('orb');
const status = document.getElementById('status');
const transcript = document.getElementById('transcript');

let ws;
let started = false;    // ¿ya hiciste el primer clic?
let paused = false;     // ¿pausaste el micrófono?
let busy = false;       // ¿Alfred está pensando o hablando?
let isPlaying = false;
let isListening = false;
const audioQueue = [];
let currentAudio = null;
let voiceOk = true;           // ¿VoiceStudio está respondiendo?
let turn = 0;                 // número del pedido en curso

// Después de contestar, sigue atento un rato sin que haya que nombrarlo.
const ATTENTIVE_MS = 10000;
let attentiveUntil = 0;
// Si está destildado, responde a todo lo que escuche.
const onlyName = document.getElementById('only-name');
onlyName.checked = localStorage.getItem('responder') !== 'siempre';
onlyName.addEventListener('change', () => {
    localStorage.setItem('responder', onlyName.checked ? 'nombre' : 'siempre');
    heard.textContent = '';
    showListening();
});

const heard = document.getElementById('heard');
let micProblem = '';          // por qué Chrome no está escuchando, si pasa
let mediaPlaying = false;     // ¿suena un video que puso Alfred? Entonces hay que nombrarlo siempre
let called = false;           // ¿lo último fue solo "Alfred"? Entonces espera el pedido, aun con un video
let heardAt = 0;              // cuándo empezó la frase que se está escuchando

let quiet = false;
let quitting = false;         // se está despidiendo: al terminar de hablar, se apaga

// ¿Sigue atento sin que lo nombren? Con un video sonando, solo si lo acaban de llamar.
const isAttentive = (when) => when < attentiveUntil && (!mediaPlaying || called);

function show(state, text) {
    // Mientras piensa, habla o espera el pedido, se baja el volumen del video.
    const now = state === 'thinking' || state === 'speaking' || (called && isAttentive(Date.now()));
    if (now !== quiet && ws?.readyState === WebSocket.OPEN) {
        quiet = now;
        ws.send(JSON.stringify({ type: 'quiet', on: now }));
    }
    orb.className = state;
    status.textContent = text;
}

function invite(preparing) {
    show('idle', preparing ? 'Preparando la voz, un momento...' : 'Haga clic en el círculo para encender a Alfred');
}

// ---------- Conexión con el servidor ----------

function connect() {
    ws = new WebSocket(`ws://${location.host}/ws`);
    ws.onopen = () => {
        if (!started) invite(false);
        else { busy = false; isPlaying = false; startListening(); }
    };
    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.type === 'stats') {
            showStats(data);
            if (data.media !== mediaPlaying) { mediaPlaying = data.media; heard.textContent = ''; showListening(); }
            if (!started) invite(data.voice === 'cargando');
            return;
        }
        if (data.type === 'proposal') return showProposal(data);
        if (data.type === 'decision') return showDecision(data);
        if (data.turn !== turn) return;   // respuesta vieja, ya interrumpida
        if (data.type === 'response') {
            addTranscript('alfred', data.text);
            voiceOk = Boolean(data.audio);
            if (data.audio) {
                audioQueue.push(data.audio);
                if (!isPlaying) playNext();
            }
        } else if (data.type === 'capture') {
            addCapture(data.image);
        } else if (data.type === 'shutdown') {
            quitting = true;
        } else if (data.type === 'done') {
            busy = false;
            if (!isPlaying) finishTurn();
        }
    };
    ws.onclose = () => {
        busy = true;
        stopAudio();
        stopListening();
        show('idle', 'Sin conexión con el servidor. Reintentando...');
        setTimeout(connect, 3000);
    };
}

function send(message) {
    if (ws.readyState !== WebSocket.OPEN) return;
    busy = true;
    stopListening();   // así Alfred no se escucha a sí mismo
    show('thinking', 'Pensando...');
    ws.send(JSON.stringify({ ...message, turn: ++turn }));
}

// Pasa el audio por un analizador para que el dial se mueva con la voz.
let audioContext = null;
let voiceGain = null;

// El volumen de la voz. Se recuerda entre una vez y otra.
const volume = document.getElementById('volume');
volume.value = localStorage.getItem('volumen') ?? 50;

// El oído no es parejo: al cuadrado, la mitad de la barra suena como la mitad.
const loudness = () => (volume.value / 100) ** 2;

function applyVolume() {
    document.getElementById('volume-value').textContent = `${volume.value}%`;
    if (voiceGain) voiceGain.gain.value = loudness();
    if (currentAudio && !currentAudio.followed) currentAudio.volume = loudness();
}

volume.addEventListener('input', () => {
    localStorage.setItem('volumen', volume.value);
    applyVolume();
});
applyVolume();

function followVoice(audio) {
    if (!audioContext || audioContext.state !== 'running') return;   // suena igual, sin dibujo
    audioContext.createMediaElementSource(audio).connect(voiceAnalyser);
    audio.followed = true;   // su volumen lo maneja voiceGain, así el dial se mueve igual
}

function prepareVoice() {
    audioContext = new AudioContext();
    voiceAnalyser = audioContext.createAnalyser();
    voiceAnalyser.fftSize = 128;
    voiceGain = audioContext.createGain();
    voiceAnalyser.connect(voiceGain).connect(audioContext.destination);
    applyVolume();
}

function finishTurn() {
    if (quitting) {
        show('idle', 'Apagando...');
        ws.send(JSON.stringify({ type: 'quit' }));
        return;
    }
    attentiveUntil = Date.now() + ATTENTIVE_MS;
    setTimeout(startListening, 300);
    setTimeout(showListening, ATTENTIVE_MS + 100);
}

// Lo calla y cancela lo que esté haciendo.
function interrupt() {
    if (!started || (!busy && !isPlaying)) return;
    if (ws.readyState !== WebSocket.OPEN) return;
    quitting = false;    // callarlo también frena el apagado
    turn++;
    ws.send(JSON.stringify({ type: 'stop', turn }));
    busy = false;
    stopAudio();
    finishTurn();
}

function stopAudio() {
    audioQueue.length = 0;
    if (currentAudio) currentAudio.pause();
    currentAudio = null;
    isPlaying = false;
}

// ---------- Voz de Alfred ----------

function playNext() {
    const b64 = audioQueue.shift();
    if (!b64) {
        isPlaying = false;
        if (busy) show('thinking', 'Pensando...');
        else finishTurn();
        return;
    }
    isPlaying = true;
    stopListening();
    show('speaking', 'Clic o Esc para interrumpir');
    const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: 'audio/mpeg' }));
    const audio = new Audio(url);
    currentAudio = audio;
    followVoice(audio);
    applyVolume();
    const next = () => {
        URL.revokeObjectURL(url);
        if (currentAudio === audio) playNext();   // si lo callaron, no sigue
    };
    audio.onended = next;
    audio.play().catch(err => { console.warn('[alfred] No se pudo reproducir', err); next(); });
}

// ---------- Oído (Web Speech API de Chrome) ----------

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

if (SpeechRecognition) {
    recognition = new SpeechRecognition();
    recognition.lang = 'es-AR';
    recognition.continuous = true;
    recognition.maxAlternatives = 5;
    recognition.interimResults = true;   // para saber cuándo empezó a hablar

    recognition.onresult = (event) => {
        if (busy || isPlaying) return;
        const last = event.results[event.results.length - 1];
        heardAt = heardAt || Date.now();
        if (micProblem) { micProblem = ''; showListening(); }
        const text = bestVersion(Array.from(last, v => v.transcript.trim()));
        // Se ve en pantalla lo que va entendiendo, aunque no sea para él.
        if (!mediaPlaying) heard.textContent = text;
        if (!last.isFinal) return;
        const attentive = isAttentive(heardAt) || (!mediaPlaying && !onlyName.checked);
        heardAt = 0;
        const kind = text ? classify(text, attentive) : 'ignore';
        if (kind === 'ignore') {    // no era para él: no sale de esta página
            heard.textContent = text && !mediaPlaying ? `Escuché "${text}", pero no oí mi nombre` : '';
            return;
        }
        heard.textContent = '';
        addTranscript('user', text);
        called = kind === 'call';
        send(kind === 'call' ? { type: 'call' } : { text });
    };
    recognition.onend = () => {
        isListening = false;
        heardAt = 0;
        setTimeout(startListening, 300);
    };
    recognition.onerror = (event) => {
        if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
            paused = true;
            show('idle', 'Chrome no tiene permiso para usar el micrófono. Habilítelo y haga clic en el círculo.');
        } else if (event.error === 'audio-capture') {
            micProblem = 'Chrome no encuentra ningún micrófono. Revise que esté conectado.';
        } else if (event.error === 'network') {
            micProblem = 'Chrome no pudo conectarse a su reconocimiento de voz. Revise internet.';
        }
    };
}

function startListening() {
    if (!recognition) return show('idle', 'Este navegador no reconoce voz. Use Google Chrome.');
    if (!started || paused || busy || isPlaying || isListening) return;
    try {
        recognition.start();
        isListening = true;
        showListening();
    } catch (e) { /* todavía se está cerrando; onend vuelve a intentar */ }
}

function showListening() {
    if (!isListening) return;
    const open = isAttentive(Date.now());
    if (micProblem) return show('idle', micProblem);
    if (!voiceOk) return show('listening', 'Sin voz: abra VoiceStudio. Mientras tanto, respondo por escrito.');
    show('listening', open ? 'Lo escucho...'
        : onlyName.checked || mediaPlaying ? 'Diga "Alfred" para hablarme. Clic para pausar.' : 'Lo escucho. Clic para pausar.');
}

function stopListening() {
    if (isListening) recognition.abort();
}

let lastClick = -1000;
orb.addEventListener('click', () => {
    // Un doble clic no tiene que encenderlo y callarlo enseguida.
    const now = performance.now(), double = now - lastClick < 600;
    lastClick = now;
    if (double) return;
    if (!started) {
        if (ws.readyState !== WebSocket.OPEN) return;
        started = true;
        prepareVoice();
        send({ type: 'start' });
    } else if (busy || isPlaying) {
        interrupt();
    } else {
        paused = !paused;
        if (paused) { stopListening(); show('idle', 'Micrófono en pausa. Clic para seguir.'); }
        else startListening();
    }
});

// ---------- Cambios propuestos en un proyecto ----------

const proposal = document.getElementById('proposal');

function element(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;   // texto, nunca HTML
    return el;
}

function button(text, className, action) {
    const b = element('button', className, text);
    b.onclick = action;
    return b;
}

function showProposal(data) {
    proposal.dataset.id = data.id;
    const decide = (type) => {
        proposal.querySelectorAll('button').forEach(b => { b.disabled = true; });
        ws.send(JSON.stringify({ type, id: data.id }));
    };
    const actions = element('div', 'actions');
    actions.append(button('Aplicar', 'apply', () => decide('approve')), button('Descartar', '', () => decide('reject')));
    const files = element('div', 'files');
    for (const f of data.files) {
        files.append(element('h3', '', `${f.path}${f.new ? ' (nuevo)' : ''}  +${f.added} −${f.removed}`));
        const pre = element('pre');
        for (const line of f.diff) {
            const kind = { '+': 'add', '-': 'del', '@': 'where' }[line[0]] || '';
            pre.append(element('div', kind, line || ' '));
        }
        if (f.hidden) pre.append(element('div', 'hidden-lines', `⚠ Hay ${f.hidden} líneas más que no se muestran`));
        files.append(pre);
    }
    proposal.replaceChildren(element('h2', '', `Cambios propuestos en ${data.project}`), actions, files);
    proposal.hidden = false;
}

function showDecision(data) {
    if (proposal.dataset.id !== data.id) return;
    const actions = element('div', 'actions');
    if (data.state === 'applied') {
        actions.append(button('Deshacer', '', (e) => {
            e.target.disabled = true;
            ws.send(JSON.stringify({ type: 'undo', id: data.id }));
        }));
    }
    actions.append(button('Cerrar', '', () => { proposal.hidden = true; }));
    proposal.replaceChildren(element('h2', '', data.text), actions);
}

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !help.open) interrupt();   // con la ayuda abierta, Esc solo la cierra
});

function addTranscript(role, text) {
    const div = document.createElement('div');
    div.className = role;
    div.textContent = text;
    transcript.appendChild(div);
    transcript.scrollTop = transcript.scrollHeight;
}

function addCapture(base64) {
    const img = document.createElement('img');
    img.src = `data:image/jpeg;base64,${base64}`;
    img.alt = 'La captura de pantalla que miró Alfred';
    transcript.querySelectorAll('img').forEach(old => old.remove());   // solo la última
    transcript.appendChild(img);
    img.onload = () => { transcript.scrollTop = transcript.scrollHeight; };
}

connect();
