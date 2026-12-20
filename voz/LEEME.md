# La voz de Alfred

Voz sintética diseñada con VoiceStudio (motor OmniVoice). No copia a ninguna persona real.

- **Audio de referencia:** `alfred-referencia.wav`
- **Texto de la referencia:** Buenas noches, señor. Me tomé la libertad de preparar su agenda para mañana. ¿Necesita algo más?

El identificador del perfil es propio de cada PC. Cómo crearlo está en el `README.md` del proyecto.

## Velocidad

1.3. No se guarda en el perfil: se manda en cada pedido (`voice_speed`, en `config.json`). Sin ese dato, suena más lenta.

## Receta original

`POST /generate` con `instruct` = `male, elderly, very low pitch`, `seed` = 7, `speed` = 0.85, `language` = es.

## Licencia

Los modelos de OmniVoice son de uso no comercial (CC-BY-NC), según su README.
