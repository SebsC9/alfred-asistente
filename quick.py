"""
Órdenes simples que no necesitan a Claude: responden al instante y no gastan plan.

Solo valen si la frase entera coincide. Ante cualquier palabra de más o
cualquier duda no se adivina nada: el pedido sigue su camino normal.
"""

import re
import unicodedata

# Chrome a veces escribe "Alfredo" o "al fred" (igual que en frontend/wake.js).
NAME = r"(?:(?:hey|ey|oye|che|hola|ok|okay) )?(?:alfre[dt]?o?|(?:al|el) ?fre[dt]o?)"
MEDIA = r"(?:el video|la musica|la cancion|el tema)"
NUMBERS = {"cero": 0, "diez": 10, "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50,
           "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100}

PHRASES = {
    "pausar": rf"pausa|pausar|pausal[oa]|pone(?:le)? pausa|(?:pausa|para|frena) {MEDIA}",
    "seguir": rf"sac[ao](?:le)? la pausa|(?:dale |pone(?:le)? )?play|(?:segui|continua|reanuda)(?: con)? {MEDIA}",
    "siguiente": r"(?:pone |pasa )?(?:al |el |a la |la )?(?:siguiente|proxim[oa]) (?:video|cancion|tema)",
    "silenciar": rf"(?:silencia|mutea) {MEDIA}",
    "sonido": rf"desmutea(?: {MEDIA})?",
    "anuncio": r"(?:salta|saltea|omiti)(?: el anuncio| la publicidad)",
    "pantalla completa": r"(?:pone(?:lo)? (?:en )?)?pantalla completa",
    "bajar": r"baja(?: mas| un poco(?: mas)?)?|segui bajando",
    "subir": r"subi(?: mas| un poco(?: mas)?)?|segui subiendo",
}
VOLUME = re.compile(r"(?:(?:pone|subi|baja|deja) )?(?:el )?volumen(?: del video| de la musica)?(?: al| a| en)? (\w+)(?: por ciento)?")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("%", " por ciento")
    text = re.sub(r"[^a-z0-9]+", " ", text).strip()
    text = re.sub(rf"^{NAME}\b|\balfred$", "", text).strip()
    return re.sub(r"^por favor\b|\bpor favor$", "", text).strip()


def match(text: str, playing: bool = False, paused: bool = False) -> dict | None:
    """La acción pedida, o None si tiene que pensarla Claude.

    playing: ¿está sonando algo? paused: ¿lo último que se hizo fue pausar?
    "Seguí" o "pará" solas pueden ser sobre otra cosa, por eso dependen de eso.
    """
    clean = normalize(text)
    if clean in ("apagate", "cerrate"):
        return {"type": "QUIT", "payload": ""}
    if playing and clean in ("para", "paralo", "parala"):
        return {"type": "TAB", "payload": "pausar"}
    if playing and clean in ("siguiente", "la siguiente", "el siguiente"):
        return {"type": "TAB", "payload": "siguiente"}
    if paused and clean in ("segui", "seguir", "continua"):
        return {"type": "TAB", "payload": "seguir"}
    for order, pattern in PHRASES.items():
        if re.fullmatch(pattern, clean):
            return {"type": "TAB", "payload": order}
    volume = VOLUME.fullmatch(clean)
    if volume:
        n = NUMBERS.get(volume[1], int(volume[1]) if volume[1].isdecimal() else -1)
        if 0 <= n <= 100:
            return {"type": "TAB", "payload": f"volumen {n}"}
    return None
