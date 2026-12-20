# Alfred, un mayordomo por voz para Windows

Le hablás, te contesta con voz propia y en español. Usa tu suscripción de Claude, sin pagar APIs aparte, y la voz se genera en tu propia PC.

![La pantalla de Alfred](docs/pantalla.png)

## Qué puede hacer

| Le decís | Qué hace |
|---|---|
| *"Alfred, ¿qué es un agujero negro?"* | Contesta en voz alta, corto y con modales de mayordomo inglés |
| *"Alfred, ¿cómo salió Argentina?"* | Lo busca en internet y te lo resume |
| *"Alfred, ¿qué noticias hay?"* | Resume las noticias del día |
| *"Alfred, poneme un video de gatos"*, *"poné uno random"* | Lo busca en YouTube y lo pone en tu Chrome |
| *"Alfred, bajá"*, *"pausalo"*, *"volumen al 30"*, *"poné el tercero"*, *"volvé atrás"* | Maneja la pestaña y el video |
| *"Alfred, abrí YouTube"*, *"pasame a la pestaña de Gmail"* | Abre una página o cambia de pestaña |
| *"Alfred, ¿qué dice este error?"* | Mira la pantalla y te explica |
| *"Alfred, ¿qué tengo abierto?"* | Te dice qué programas están abiertos |
| *"Alfred, cerrá Discord y Spotify"* | Los cierra como si apretaras la X |
| *"Alfred, abrí Steam"*, *"minimizá Chrome"* | Abre lo que esté en el menú Inicio, o minimiza lo abierto |
| *"Alfred, abrí Steam, poné lofi y minimizá Discord"* | Hace todo, en orden |
| *"Alfred, cuando te diga modo programar, abrí VS Code y poné lofi"* | Crea una rutina: después alcanza con decir *"Alfred, modo programar"* |
| *"Alfred, recordá que los martes tengo gimnasio"* | Lo guarda y lo usa en otras charlas |
| *"Alfred, olvidá lo del gimnasio"* | Lo borra |
| *"Alfred, ¿cómo está la PC?"* | Te cuenta cómo andan el procesador, la memoria, la placa y los discos |
| *"Alfred, creá un proyecto llamado Agenda con una página para anotar tareas"* | Lo prepara y te lo muestra antes de guardarlo |
| *"Alfred, en Agenda cambiá el fondo a azul"* | Propone el cambio y espera tu clic |

Además:

- **Responde a su nombre.** Después de contestar, sigue atento 10 segundos sin que lo nombres. También se puede hacer que responda siempre.
- **Las órdenes simples son inmediatas.** *"Pausá"*, *"sacale la pausa"*, *"siguiente canción"*, *"volumen 30"* o *"apagate"* se resuelven en tu PC, sin pasar por Claude ni gastar tu plan.
- **Se lo puede interrumpir** con un clic o con Esc.
- **Tiene una ayuda a mano.** El botón *Qué puede hacer*, arriba a la derecha, muestra tus rutinas y ejemplos de todo lo que se le puede pedir.
- **Muestra el estado de la PC** en vivo: procesador, memoria, placa de video, discos, red y los programas que más memoria usan.

## Qué necesitás

- Windows 10 u 11.
- [Google Chrome](https://www.google.com/chrome/), que es el que entiende lo que decís.
- [Claude Code](https://claude.com/claude-code) instalado y con la sesión iniciada en una suscripción de Claude.
- [uv](https://docs.astral.sh/uv/) o Python 3.10 o más nuevo.
- **VoiceStudio**, gratis en la Microsoft Store, para la voz. Ocupa unos 20 GB con sus modelos. Sin él, Alfred contesta por escrito.

Está probado en una sola PC: Windows 11, Ryzen 5 5600G, 16 GB de memoria y una RTX 5070 de 12 GB. Con una placa más chica puede ser más lento. Los datos de la placa de video solo aparecen si es NVIDIA.

## Cómo se instala

1. Descargá este repositorio (botón **Code**, **Download ZIP**) y descomprimilo donde vaya a quedar.
2. Abrí PowerShell en esa carpeta y ejecutá:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\instalar.ps1
   ```

   Instala las dependencias dentro de la misma carpeta, crea `config.json`, la carpeta `Documentos\Proyectos` y un ícono en el escritorio. No pide permisos de administrador.
3. Abrí VoiceStudio y esperá a que termine de bajar sus modelos.
4. Doble clic en el ícono **Alfred** y después en el círculo. Chrome te va a pedir permiso para usar el micrófono.

### La extensión, para que maneje tu Chrome

Sin ella Alfred abre páginas, pero no puede poner videos, bajar ni pausar.

1. En tu Chrome, entrá a `chrome://extensions`.
2. Activá **Modo de desarrollador**, arriba a la derecha.
3. Apretá **Cargar descomprimida** y elegí la carpeta `extension` de este proyecto.

En la pantalla de Alfred, **Chrome** tiene que pasar a *Conectado*; puede tardar hasta 30 segundos.

### Las pestañas

Alfred reutiliza dos pestañas, una para videos y otra para páginas. Si el sitio ya está abierto, pasa a esa. Para tener otra, pedísela: *"abrilo en una pestaña nueva"*. Si en la suya dejaste algo a medio escribir, no la pisa; y si le pedís cerrarla, recargarla o volver atrás, primero te avisa.

### Las rutinas

Una rutina es una frase tuya que hace varias cosas juntas, hasta 8. Se crean, se cambian y se borran hablando:

- *"Alfred, creá una rutina: cuando te diga buen día, abrí Gmail y contame las noticias"*
- *"Alfred, agregale a modo programar que minimice Discord"*
- *"Alfred, ¿qué rutinas tengo?"*, *"borrá la rutina modo programar"*

Puede abrir, cerrar y minimizar programas, abrir páginas, poner y manejar videos, buscar algo, decir una frase o apagarse. No puede tocar proyectos ni recuerdos. Al guardarla te dice qué entendió. Al usarla, los pasos se hacen sin consultar a Claude, salvo buscar o contar noticias. Quedan en `rutinas.json`, que se puede editar a mano.

### El volumen de su voz

La barra **Voz de Alfred**, debajo del círculo, cambia solo su voz. Se recuerda para la próxima vez.

### Apagarlo

Decile *"Alfred, apagate"* (o *"cerrá todo"*): se despide y cierra VoiceStudio y su ventana. Tus otros programas no se tocan. Si te arrepentís, apretá Esc mientras se despide.

Al cerrar la ventana, Alfred se apaga. VoiceStudio queda abierto.

### Ponerle la voz de la captura

Alfred arranca con la voz por defecto de VoiceStudio. Para usar la suya, creá en VoiceStudio un perfil de voz con el audio [voz/alfred-referencia.wav](voz/alfred-referencia.wav) y este texto:

> Buenas noches, señor. Me tomé la libertad de preparar su agenda para mañana. ¿Necesita algo más?

Para ver el identificador del perfil, con VoiceStudio abierto:

```powershell
(Invoke-RestMethod http://127.0.0.1:3900/elevenlabs/v1/voices).voices | Select-Object voice_id, name
```

Copialo en `voice_id`, dentro de `config.json`, y volvé a abrir Alfred. Es una voz sintética diseñada desde cero: no copia a ninguna persona.

## Configuración

Todo está en `config.json`:

| Campo | Para qué sirve |
|---|---|
| `user_name`, `user_address` | Tu nombre y cómo querés que te trate ("señor", "señora" o vacío) |
| `city` | Tu ciudad, para el clima del saludo. Vacía, no consulta nada |
| `voice_id`, `voice_speed` | La voz y su velocidad |
| `claude_model` | El modelo para charlar. `haiku` es el más rápido |
| `projects_dirs` | Las carpetas con proyectos a las que puede entrar |
| `projects_model` | El modelo para trabajar en proyectos |

## Privacidad y seguridad

**Qué sale de tu PC**

- El audio del micrófono va a Google, porque el reconocimiento de voz es el de Chrome.
- Lo que le decís a Alfred va a Claude, junto con la hora, el estado de la PC, lo que recuerda y los nombres de tus proyectos y de los programas abiertos. Los títulos de las ventanas no se mandan. Lo que escucha sin su nombre no se manda, salvo que actives "responder siempre".
- El contenido de un proyecto va a Claude cuando le pedís algo sobre él.
- Cuando le pedís que mire la pantalla, la captura entera del monitor va a Claude, con todo lo que se vea. Te la muestra y no la guarda. Nunca mira por su cuenta.
- Si configurás una ciudad, se consulta en wttr.in.

**Qué queda en tu PC**

- La voz se genera localmente.
- Los recuerdos están en `memoria.md` y las rutinas en `rutinas.json`; podés editar los dos. `alfred.log` guarda lo último que conversaste.

**Qué puede tocar**

- Solo entra a las carpetas de `projects_dirs`. Trabaja sobre una copia, te muestra los cambios y los aplica únicamente si hacés clic en **Aplicar**. Guarda un respaldo y se puede deshacer.
- No ve los archivos que suelen tener claves, como `.env`, ni puede borrar archivos. Al trabajar en un proyecto no puede ejecutar nada.
- Cierra programas como si apretaras la X: si hay algo sin guardar, el programa pregunta. Solo termina del todo uno que ya cerró y quedó al lado del reloj, y si se lo volvés a pedir. No puede cerrar Windows, VoiceStudio ni Claude, y para cerrar todo pide confirmación.
- En Chrome sigue enlaces, se desplaza y usa los controles del video. No aprieta botones, no completa formularios y no compra ni envía nada. La extensión necesita el permiso de *leer y modificar las páginas* para poder bajar o pausar; no manda el contenido de las páginas a nadie, y solo recibe órdenes del servidor de Alfred en tu PC. Su código está en [extension/worker.js](extension/worker.js).
- El servidor solo acepta conexiones de su propia página y de su extensión, y desde esta PC.

Todo lo que hace cuenta para los límites de tu plan de Claude. Los proyectos gastan más que la charla.

## Cómo funciona

```text
Micrófono → Chrome (voz a texto) → servidor local → Claude Code (piensa)
Parlantes ← Chrome ← VoiceStudio (texto a voz, en tu PC) ← respuesta
```

| Archivo | Qué hace |
|---|---|
| `alfred/server.py` | Une todo: recibe lo que decís, consulta a Claude y manda la voz |
| `alfred/brain.py` | Mantiene abierta una conversación con `claude -p`, sin herramientas ni acceso a tus archivos |
| `alfred/quick.py` | Las órdenes simples, que no necesitan a Claude |
| `alfred/browser_tools.py` | Busca en internet |
| `alfred/web.py` y `extension/` | Manejan las pestañas y los videos de tu Chrome |
| `alfred/screen.py` | Saca la captura cuando le pedís que mire |
| `alfred/memory.py` | Los recuerdos |
| `alfred/routines.py` | Las rutinas |
| `alfred/projects.py` | Copia, propone, aplica, respalda y deshace cambios en proyectos |
| `alfred/programs.py` | Ve, cierra, abre y minimiza programas |
| `alfred/stats.py` | Lee el estado de la PC |
| `frontend/` | La pantalla, el oído (`wake.js` reconoce el nombre) y el dial |
| `abrir_alfred.pyw` | Lo que ejecuta el ícono |
| `voz/` | El audio de la voz y cómo se hizo |
| `tests/` | Las pruebas |

Para probar los cambios:

```powershell
node tests\test_wake.js
.venv\Scripts\python.exe tests\test_memory.py
.venv\Scripts\python.exe tests\test_projects.py
.venv\Scripts\python.exe tests\test_programs.py
.venv\Scripts\python.exe tests\test_web.py
.venv\Scripts\python.exe tests\test_quick.py
.venv\Scripts\python.exe tests\test_failures.py
.venv\Scripts\python.exe tests\test_routines.py
```

## Si algo falla

| Qué pasa | Qué revisar |
|---|---|
| Contesta solo por escrito | Que VoiceStudio esté abierto. Al arrancar tarda cerca de un minuto |
| Dice "no oí mi nombre" | Chrome entendió otra cosa. Repetilo, o destildá "Responder solo si digo Alfred" |
| No escucha nada | El permiso del micrófono en Chrome y cuál es el micrófono predeterminado de Windows |
| No se abre, o dice que algo falló | El motivo está en `alfred.log` |
| No maneja los videos | Que en la pantalla de Alfred diga *Chrome: Conectado*, y que la extensión esté en el perfil de Chrome que usás |
| Moviste la carpeta | Borrá `.venv` y volvé a ejecutar `instalar.ps1` |

## Cómo se desinstala

Quitá la extensión en `chrome://extensions`, borrá la carpeta, el ícono del escritorio y, si no lo usás para otra cosa, VoiceStudio. Tus proyectos están en `Documentos\Proyectos`: guardalos si los querés.

## Créditos y licencia

Alfred parte de [jarvis-voice-assistant](https://github.com/Julian-Ivanov/jarvis-voice-assistant), de **Julian Ivanov**, que lo publicó bajo licencia MIT. De ahí vienen la idea, el servidor local y la primera pantalla. Esta versión pasa todo al español, reemplaza las APIs pagas por Claude Code y una voz local, y agrega la memoria, los proyectos y el panel de la PC. Está hecha con [Claude Code](https://claude.com/claude-code).

El código se comparte bajo [licencia MIT](LICENSE). Los modelos de voz de VoiceStudio (OmniVoice) tienen su propia licencia, **de uso no comercial**, y lo mismo vale para el audio de `voz/`.

Es un proyecto personal de un fan, sin relación con DC, Anthropic ni Google.
