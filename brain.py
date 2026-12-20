"""
El cerebro de Alfred: un proceso de Claude Code que usa tu suscripción.

En vez de abrir `claude` para cada pregunta (lento), se abre uno por
conversación y queda vivo. Le escribimos una línea JSON por mensaje y leemos
la respuesta, también en JSON. La memoria de la charla vive en ese proceso.
"""

import asyncio
import json
import os
import shutil
import tempfile


class BrainError(Exception):
    pass


def _clean_env() -> dict:
    """Entorno sin claves de API: así nunca se usa la API paga por accidente."""
    return {
        k: v for k, v in os.environ.items()
        if not k.upper().startswith(("ANTHROPIC_", "CLAUDE_CODE_")) and k.upper() != "CLAUDECODE"
    }


class Brain:
    def __init__(self, system_prompt, model: str = "haiku", timeout: float = 60, tools: str = "", cwd: str = None):
        self.system_prompt = system_prompt  # función que devuelve el texto
        self.model = model
        self.timeout = timeout
        self.tools = tools  # vacío = solo conversar
        self.proc = None
        self.cwd = cwd  # si se indica, Claude queda encerrado en esa carpeta
        self.info = {}
        self.closed = False
        self._lock = asyncio.Lock()

    async def _start(self):
        exe = shutil.which("claude")
        if not exe:
            raise BrainError("No encuentro el programa 'claude'.")
        workdir = self.cwd or os.path.join(tempfile.gettempdir(), "alfred-cerebro")
        os.makedirs(workdir, exist_ok=True)
        self.proc = await asyncio.create_subprocess_exec(
            exe, "-p",
            "--model", self.model,
            "--system-prompt", self.system_prompt(),
            "--input-format", "stream-json",
            "--output-format", "stream-json", "--verbose",
            # Aislamiento: solo puede conversar, o usar lo que diga self.tools.
            "--tools", self.tools,       # sin leer archivos ni ejecutar comandos
            *(["--allowedTools", self.tools] if self.tools else []),
            *(["--restricted"] if self.cwd else []),
            "--strict-mcp-config",       # sin conectores (Gmail, Notion, etc.)
            "--safe-mode",               # sin hooks ni CLAUDE.md
            "--setting-sources", "",     # sin tu configuración ni tus plugins
            "--disable-slash-commands",  # sin skills ni comandos
            "--no-session-persistence",  # no guarda la charla en disco
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=workdir,
            env=_clean_env(),
            limit=8 * 1024 * 1024,
        )

    async def _read_reply(self) -> str:
        while True:
            line = await self.proc.stdout.readline()
            if not line:
                raise BrainError("El proceso de Claude se cerró.")
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "system" and event.get("subtype") == "init":
                self.info = event
            elif event.get("type") == "result":
                if event.get("is_error"):
                    raise BrainError(str(event.get("result") or event.get("subtype")))
                return (event.get("result") or "").strip()

    async def ask(self, text: str, image: str = None) -> str:
        """image: un JPEG en base64, para que además mire algo."""
        # Si te interrumpen, la respuesta en curso termina de leerse en segundo
        # plano: así no hay que reiniciar Claude y no se pierde la charla.
        task = asyncio.create_task(self._ask(text, image))
        task.add_done_callback(lambda t: t.cancelled() or t.exception())
        return await asyncio.shield(task)

    async def _ask(self, text: str, image: str = None) -> str:
        async with self._lock:
            if self.closed:
                raise BrainError("La conversación ya terminó.")
            try:
                if self.proc is None or self.proc.returncode is not None:
                    await self._start()
                content = [{"type": "text", "text": text}]
                if image:
                    source = {"type": "base64", "media_type": "image/jpeg", "data": image}
                    content.insert(0, {"type": "image", "source": source})
                message = {"type": "user", "message": {"role": "user", "content": content}}
                self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
                await self.proc.stdin.drain()
                return await asyncio.wait_for(self._read_reply(), self.timeout)
            except BaseException as e:
                # Si algo falla a mitad de camino, descartamos el proceso para
                # que una respuesta atrasada no se mezcle con la siguiente.
                await self._kill()
                if isinstance(e, (BrainError, asyncio.CancelledError)):
                    raise
                raise BrainError(f"{type(e).__name__}: {e}") from e

    async def close(self):
        self.closed = True
        await self._kill()

    async def _kill(self):
        proc, self.proc = self.proc, None
        if proc and proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                return
            await proc.wait()
