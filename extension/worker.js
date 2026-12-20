// La extensión de Alfred: recibe sus órdenes y las hace en este Chrome.
//
// Se conecta solo con el servidor de Alfred, en esta misma PC. Puede abrir
// páginas, seguir enlaces, desplazarse y usar los controles de un video. No
// aprieta botones, no completa formularios y no manda el contenido de las
// páginas: a Alfred le llega, como mucho, el título de lo que abrió.

const ALFRED = 'ws://127.0.0.1:8340/extension';
const NOT_FOR_ME = /cerrar sesion|salir|log ?out|sign ?out|eliminar|borrar|delete|comprar|pagar|buy|checkout|desuscrib|unsubscribe|darse de baja/;

class Say extends Error {}   // algo que se le puede decir al usuario tal cual

let socket = null;
let ducked = [];             // pestañas a las que les bajó el volumen

// ---------- Conexión ----------

function connect() {
    if (socket && socket.readyState <= WebSocket.OPEN) return;
    socket = new WebSocket(ALFRED);
    socket.onmessage = async (event) => {
        const { id, kind, payload } = JSON.parse(event.data);
        if (kind === 'PING') return;    // solo para que Chrome no duerma la extensión
        if (kind === 'VERSION') return update(payload);
        let reply;
        try {
            reply = { id, value: await COMMANDS[kind](payload) ?? '' };
        } catch (e) {
            reply = { id, error: e instanceof Say ? e.message : 'Chrome no me deja hacer eso en esta página.', detail: String(e) };
        }
        socket.send(JSON.stringify(reply));
    };
    socket.onerror = () => {};          // Alfred está apagado: se prueba de nuevo más tarde
}

// Si en la carpeta hay otra versión, la extensión se recarga sola. Prueba una
// vez por versión, para no quedar recargándose sin fin.
async function update(version) {
    if (version === chrome.runtime.getManifest().version) return;
    if ((await chrome.storage.local.get('tried')).tried === version) return;
    await chrome.storage.local.set({ tried: version });
    chrome.runtime.reload();
}

chrome.alarms.create('connect', { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(connect);
chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
chrome.tabs.onUpdated.addListener(connect);
connect();

// ---------- Pestañas ----------

const sleep = ms => new Promise(r => setTimeout(r, ms));
const normalize = text => text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
const isYouTube = tab => /^https:\/\/(www|music)\.youtube\.com\//.test(tab?.url || '');

async function activeTab() {
    const window = await chrome.windows.getLastFocused({ windowTypes: ['normal'] }).catch(() => null);
    const [tab] = window ? await chrome.tabs.query({ active: true, windowId: window.id }) : [];
    if (!tab) throw new Say('No hay ninguna pestaña abierta.');
    return tab;
}

// Alfred reutiliza dos pestañas: una para videos y otra para páginas, así
// abrir una página no corta la música. Se anotan en Chrome y no en una
// variable, porque la extensión se duerme y la perdería.
async function tabOf(slot) {
    const id = (await chrome.storage.session.get(slot))[slot];
    return id === undefined ? null : chrome.tabs.get(id).catch(() => null);
}

async function remember(slot, tab) {
    const other = slot === 'video' ? 'page' : 'video';
    if ((await tabOf(other))?.id === tab.id) await chrome.storage.session.remove(other);
    await chrome.storage.session.set({ [slot]: tab.id });
}

// ¿El usuario dejó algo a medio escribir ahí? Entonces no se la pisa. Los
// editores de correo o chat no son cuadros de texto comunes, y algunos están
// en un marco aparte. Lo escrito en un buscador no cuenta.
const hasDraft = tab => chrome.scripting.executeScript({
    target: { tabId: tab.id, allFrames: true },
    func: () => {
        const search = '[role="search"], [role="combobox"], [role="searchbox"], form[action*="search"]';
        return [...document.querySelectorAll('textarea, [contenteditable]')].some(e => e.checkVisibility() && !e.closest(search)
            && (e.matches('textarea') ? e.value.trim() && e.value !== e.defaultValue : e.isContentEditable && e.innerText.trim()));
    },
}).then(frames => frames.some(f => f.result)).catch(() => false);

// Cerrar, recargar o volver atrás es sobre esa página: se avisa una vez y, si insiste, se hace.
let warned = { id: null, at: 0 };
async function careful(tab) {
    const insists = warned.id === tab.id && Date.now() - warned.at < 60000;
    if (!insists && await hasDraft(tab)) {
        warned = { id: tab.id, at: Date.now() };
        throw new Say('Ahí hay algo a medio escribir y se perdería. Si quiere que siga igual, pídamelo otra vez.');
    }
    warned = { id: null, at: 0 };
    return tab.id;
}

async function tabFor(slot, fresh) {
    let tab = null;
    if (!fresh) {
        tab = await tabOf(slot);
        if (!tab && slot === 'video') {    // si ya hay un YouTube abierto, se usa ese
            const open = (await chrome.tabs.query({})).filter(isYouTube);
            tab = open.find(t => t.active) || open[0] || null;
        }
        if (tab && await hasDraft(tab)) tab = null;
    }
    tab = tab || await newTab();
    await remember(slot, tab);
    return tab;
}

// El video del que se habla: el que suena; si no, el que se ve; si no, el último que puso Alfred.
async function videoTab() {
    const sounding = await chrome.tabs.query({ audible: true });
    const active = await activeTab();
    const last = await tabOf('video');
    return sounding.find(t => t.id === last?.id) || sounding.find(t => t.id === active.id) || sounding[0]
        || (isYouTube(active) ? active : last || active);
}

async function inPage(tab, func, ...args) {
    const [result] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func, args });
    return result.result;
}

async function focus(tab) {
    await chrome.tabs.update(tab.id, { active: true });
    await chrome.windows.update(tab.windowId, { focused: true });
}

async function go(tab, url) {
    if (!/^https?:\/\//.test(url)) throw new Say('Solo puedo abrir páginas web.');
    let stop;
    const loaded = new Promise(resolve => {
        stop = (id, change, now) => { if (id === tab.id && change.status === 'complete' && now.url !== 'about:blank') resolve(); };
        chrome.tabs.onUpdated.addListener(stop);
    });
    await chrome.tabs.update(tab.id, { url });
    await focus(tab);
    await Promise.race([loaded, sleep(15000)]);
    chrome.tabs.onUpdated.removeListener(stop);
}

async function newTab() {
    const window = await chrome.windows.getLastFocused({ windowTypes: ['normal'] }).catch(() => null);
    if (!window) return (await chrome.windows.create({ url: 'about:blank', state: 'maximized' })).tabs[0];
    const [active] = await chrome.tabs.query({ active: true, windowId: window.id });
    if (active && /^(about:blank|chrome:\/\/(newtab|new-tab-page)\/?)$/.test(active.url)) return active;
    return chrome.tabs.create({ windowId: window.id, url: 'about:blank' });
}

// ---------- Funciones que corren dentro de la página ----------

function readResults() {
    // Los anuncios usan otro elemento, así que no entran.
    return [...document.querySelectorAll('ytd-video-renderer a#video-title')].slice(0, 12)
        .map(a => ({ text: a.title || a.innerText, href: a.href }));
}

function readLinks() {
    const seen = new Map();
    for (const a of document.querySelectorAll('a[href]')) {
        const box = a.getBoundingClientRect();
        if (box.width < 2 || box.height < 2 || !a.checkVisibility()) continue;
        const text = (a.title || a.innerText || a.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
        if (text.length < 2 || !/^https?:/.test(a.href)) continue;
        const video = /youtube\.com\/(watch|shorts\/)/.test(a.href);
        const entry = { text: text.slice(0, 150), href: a.href, video, below: box.bottom > 0 };
        // La miniatura lleva al mismo video, pero su texto es la duración: vale el otro.
        const key = video ? a.href.split('&')[0] : a.href + text;
        const before = seen.get(key);
        if (!before) seen.set(key, entry);
        else if (/^\d+[:.]\d/.test(before.text) && !/^\d+[:.]\d/.test(text)) before.text = entry.text;
    }
    return [...seen.values()];
}

async function handleVideo(order, n) {
    const v = document.querySelector('video.html5-main-video') || document.querySelector('video');
    if (!v || !v.currentSrc) return 'sin video';
    const click = selector => document.querySelector(selector)?.click();
    switch (order) {
        case 'pausar': v.pause(); break;
        case 'seguir': await v.play(); break;
        case 'arrancar':
            for (let i = 0; i < 25 && !(v.currentTime > 0 && !v.paused); i++) {
                if (v.paused) await v.play().catch(() => {});
                await new Promise(r => setTimeout(r, 200));
            }
            return v.paused ? 'no arranca' : '';
        case 'silenciar': v.muted = true; break;
        case 'sonido': v.muted = false; break;
        case 'volumen':
            v.muted = false;
            // Mientras Alfred habla está bajito: se cambia el que va a quedar después.
            if (v.alfredBefore !== undefined) v.alfredBefore = n; else v.volume = n;
            break;
        case 'mover': v.currentTime = Math.max(0, v.currentTime + n); break;
        case 'reiniciar': v.currentTime = 0; await v.play(); break;
        case 'anuncio': {
            const ad = () => document.querySelector('.ad-showing');
            if (!ad()) return 'sin anuncio';
            click('.ytp-skip-ad-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button');
            await new Promise(r => setTimeout(r, 1000));
            return ad() ? 'sigue el anuncio' : '';
        }
        case 'cine': {   // el modo ancho de YouTube, para acompañar la pantalla completa
            const wide = document.querySelector('ytd-watch-flexy')?.hasAttribute('theater');
            if (wide !== undefined && wide !== Boolean(n)) click('.ytp-size-button');
            if (n) window.scrollTo({ top: 0 });
            break;
        }
        case 'callar':
            if (v.alfredBefore === undefined) { v.alfredBefore = v.volume; v.volume = Math.min(v.volume, 0.12); }
            break;
        case 'devolver':
            if (v.alfredBefore !== undefined) { v.volume = v.alfredBefore; delete v.alfredBefore; }
            break;
    }
    return '';
}

// ---------- Órdenes ----------

async function play(tab, video) {
    const last = await tabOf('video');
    if (last && last.id !== tab.id) await inPage(last, handleVideo, 'pausar', null).catch(() => {});   // que no suenen dos
    await go(tab, video.href);
    await remember('video', tab);
    const problem = await inPage(tab, handleVideo, 'arrancar', null);
    return { title: video.text, stuck: problem === 'no arranca' };
}

async function open({ url, fresh, keep }) {
    const wanted = new URL(url);
    const youtube = isYouTube({ url: wanted.href });
    if (!fresh && !youtube) {
        // Si el sitio ya está abierto, alcanza con pasar a esa pestaña.
        const host = u => u.host.replace(/^www\./, '');
        const home = wanted.pathname === '/' && !wanted.search;
        const already = (await chrome.tabs.query({ url: ['http://*/*', 'https://*/*'] }))
            .find(t => t.url === wanted.href || home && host(new URL(t.url)) === host(wanted));
        if (already) return focus(already);
    }
    await go(await tabFor(youtube ? 'video' : 'page', fresh || (keep && !youtube)), url);
}

async function watch({ url, random, here, fresh }) {
    const tab = here ? await activeTab() : await tabFor('video', fresh);
    if (!here) await go(tab, url);
    let videos = [];
    for (let i = 0; i < 40 && !videos.length; i++) {
        // Mientras la página cambia, Chrome puede contestar con error o con nada.
        videos = await inPage(tab, readResults).catch(() => null) || [];
        if (!videos.length) await sleep(250);
    }
    if (!videos.length) throw new Say('No encontré videos de eso.');
    return play(tab, videos[random ? Math.floor(Math.random() * videos.length) : 0]);
}

async function pick(wanted) {
    let tab = await activeTab();
    const links = await inPage(tab, readLinks) || [];
    let choice;
    if (/^\d+$/.test(wanted.trim())) {
        const n = Number(wanted);
        const videos = links.filter(l => l.video);
        const ahead = videos.filter(l => l.below);
        choice = (ahead.length ? ahead : videos)[n - 1];
        if (!choice) throw new Say(`No veo un video número ${n} en la página.`);
    } else {
        const words = normalize(wanted).split(' ').filter(w => !/^(el|la|los|las|de|del|un|una|que|dice|video|)$/.test(w));
        const score = link => {
            const text = new Set(normalize(link.text).split(' '));
            return words.filter(w => text.has(w)).length / (words.length || 1) + (link.video ? 0.01 : 0) - link.text.length / 1e5;
        };
        choice = links.sort((a, b) => score(b) - score(a))[0];
        if (!choice || score(choice) < 0.49) throw new Say(`No encuentro ${wanted} en la página.`);
    }
    // Acá están las cuentas del usuario: lo delicado lo hace él.
    if (NOT_FOR_ME.test(normalize(choice.text))) throw new Say('Ese enlace prefiero que lo apriete usted.');
    if (await hasDraft(tab)) tab = await newTab();
    if (choice.video) return play(tab, choice);
    await go(tab, choice.href);
    return { title: choice.text, link: true };
}

async function control(order) {
    const words = normalize(order).split(' ');
    const verb = words[0];
    const number = Number(words.find(w => /^\d+$/.test(w)) ?? NaN);

    if (verb === 'ir') {
        const tabs = await chrome.tabs.query({});
        const wanted = words.slice(1);
        const score = t => wanted.filter(w => normalize(`${t.title} ${t.url.split('/')[2] || ''}`).includes(w)).length;
        const best = tabs.sort((a, b) => score(b) - score(a))[0];
        if (!best || !wanted.length || !score(best)) throw new Say(`No veo una pestaña de ${wanted.join(' ')}.`);
        return focus(best);
    }
    if (verb === 'pestana') {
        const tab = await activeTab();
        const tabs = await chrome.tabs.query({ windowId: tab.windowId });
        const step = words[1] === 'anterior' ? -1 : 1;
        return focus(tabs[(tab.index + step + tabs.length) % tabs.length]);
    }
    if (verb === 'cerrar') return chrome.tabs.remove(await careful(words[1] === 'video' ? await videoTab() : await activeTab()));
    if (verb === 'recargar') return chrome.tabs.reload(await careful(await activeTab()));
    if (verb === 'atras') {
        return chrome.tabs.goBack(await careful(await activeTab())).catch(() => { throw new Say('No hay una página anterior.'); });
    }
    if (['bajar', 'subir', 'principio', 'final'].includes(verb)) {
        return inPage(await activeTab(), (verb, times) => {
            if (location.pathname.startsWith('/shorts/') && (verb === 'bajar' || verb === 'subir')) {
                document.querySelector(`#navigation-button-${verb === 'bajar' ? 'down' : 'up'} button`)?.click();
            } else if (verb === 'principio' || verb === 'final') {
                scrollTo({ top: verb === 'final' ? document.documentElement.scrollHeight : 0, behavior: 'smooth' });
            } else {
                scrollBy({ top: (verb === 'bajar' ? 1 : -1) * times * innerHeight * 0.8, behavior: 'smooth' });
            }
        }, verb, Math.min(number || 1, 10));
    }

    // De acá en más, son órdenes para el video.
    const tab = await videoTab();
    const video = async (what, n = null) => {
        const problem = await inPage(tab, handleVideo, what, n);
        if (problem === 'sin video') throw new Say('No hay ningún video puesto.');
        if (problem === 'sin anuncio') throw new Say('Ahora no hay un anuncio.');
        if (problem === 'sigue el anuncio') throw new Say('Ese anuncio todavía no se puede saltar, o YouTube quiere que lo haga usted.');
    };
    if (['pausar', 'seguir', 'silenciar', 'sonido', 'reiniciar', 'anuncio'].includes(verb)) return video(verb);
    if (verb === 'volumen' && number >= 0) return video('volumen', Math.min(number, 100) / 100);
    if (verb === 'adelantar') return video('mover', number || 10);
    if (verb === 'retroceder') return video('mover', -(number || 10));
    if (verb === 'siguiente') {
        await inPage(tab, () => document.querySelector('.ytp-next-button')?.click());
        for (let i = 0; i < 20; i++) {
            await sleep(200);
            if ((await chrome.tabs.get(tab.id)).url !== tab.url) return;
        }
        throw new Say('No hay un video siguiente.');
    }
    if (verb === 'pantalla') {
        // Chrome solo deja que el video ocupe todo con un clic real: se agranda la ventana.
        const { state } = await chrome.windows.get(tab.windowId);
        const enter = state !== 'fullscreen';
        await focus(tab);
        await chrome.windows.update(tab.windowId, { state: enter ? 'fullscreen' : 'maximized' });
        return video('cine', enter ? 1 : 0);
    }
    throw new Say('Eso no lo sé hacer con la página.');
}

const COMMANDS = {
    OPEN: open,
    WATCH: watch,
    PICK: pick,
    TAB: async order => { await control(order); },
    PLAYING: async () => (await chrome.tabs.query({ audible: true })).length > 0,
    QUIET: async on => {
        if (on) ducked = (await chrome.tabs.query({ audible: true })).map(t => t.id);
        await Promise.all(ducked.map(id => inPage({ id }, handleVideo, on ? 'callar' : 'devolver', null).catch(() => {})));
        if (!on) ducked = [];
    },
};
