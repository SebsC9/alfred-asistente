// Palabra de activación: decide si lo que se escuchó iba dirigido a Alfred.
// Corre en la página: lo que no pasa este filtro no se manda al servidor.

// Chrome a veces escribe "Alfredo" o "al fred". Eso vale solo al empezar la
// frase, para no confundirlo con "ayer hablé con Alfredo".
const MISHEARD = /^\W*((?:hey|ey|oye|che|hola|ok|okay)\W+)?(?:alfredo|(?:al|el) ?fre[dt]o?)\b/;
const WAKE_NAME = /\balfre[dt]?\b/;

function normalize(text) {
    return text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}

// Devuelve 'ignore' (no era para él), 'call' (solo lo nombraron) o 'ask'.
// attentive: ¿está en los segundos de charla en que no hace falta nombrarlo?
function classify(text, attentive) {
    const clean = normalize(text).replace(MISHEARD, '$1alfred');
    if (!WAKE_NAME.test(clean)) return attentive ? 'ask' : 'ignore';
    const rest = clean.replace(WAKE_NAME, ' ').replace(/\b(?:hey|ey|oye|che|hola|ok|okay)\b/g, ' ');
    return /[a-z0-9]/.test(rest) ? 'ask' : 'call';
}

// Chrome da varias versiones de lo que oyó: si en alguna está el nombre, vale esa.
function bestVersion(versions) {
    return versions.find(v => classify(v, false) !== 'ignore') || versions[0] || '';
}

if (typeof module !== 'undefined') module.exports = { classify, bestVersion };
