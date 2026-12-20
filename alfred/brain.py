"""
El cerebro de Alfred: un proceso de Claude Code que usa tu suscripción.

En vez de abrir `claude` para cada pregunta (lento), se abre uno por
conversación y queda vivo. Le escribimos una línea JSON por mensaje y leemos
la respuesta, también en JSON. La memoria de la charla vive en ese proceso.
"""

import asyncio
import json
import os
import re
import shutil
import tempfile
import uuid


class BrainError(Exception):
    """kind dice el motivo, para poder explicarlo: limite, internet, sesion,
    saturado, demora u otro."""

    def __init__(self, text: str, kind: str = "otro"):
        super().__init__(text)
        self.kind = kind
        self.resets = None     # si es el límite del plan, cuándo se renueva
        self.forgot = False    # ¿hubo que reiniciar a Claude y se perdió la charla?


class _Answered(BrainError):
    """Claude contestó con un error, pero el proceso sigue sano."""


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
        self.closed = False
        self._limit = {}       # lo último que dijo Claude sobre los límites del plan
        self._retry = None     # el último reintento del pedido en curso
        self._talked = False   # ¿hay una charla que se pueda perder?
        self._lock = asyncio.Lock()

    async def _start(self):
        exe = shutil.which("claude")
        if not exe:
            raise BrainError("No encuentro el programa 'claude'.", "falta")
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

    def _explain(self, text: str) -> tuple[str, str]:
        """El motivo de un error que contestó Claude."""
        if self._limit.get("status") == "rejected" or re.search(r"(usage|session|weekly|hit your).{0,20}limit", text, re.I):
            return text, "limite"
        if re.search(r"/login|log ?in|oauth|api key|authenticat", text, re.I):
            return text, "sesion"
        if re.search(r"unable to connect|connection error|ENOTFOUND|ECONN", text, re.I):
            return text, "internet"
        if re.search(r"overloaded|\b5\d\d\b", text, re.I):
            return text, "saturado"
        return text, "otro"

    async def _read_reply(self) -> str:
        self._retry = None
        while True:
            line = await self.proc.stdout.readline()
            if not line:
                raise BrainError("El proceso de Claude se cerró.")
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "rate_limit_event":
                self._limit = event.get("rate_limit_info") or {}
            elif event.get("type") == "system" and event.get("subtype") == "api_retry":
                self._retry = event
                # Sin conexión, Claude insiste en silencio más de un minuto. Al
                # cuarto intento (unos 6 segundos) conviene avisar.
                if event.get("error_status") is None and event.get("attempt", 0) >= 4:
                    raise BrainError("Claude no logra conectarse.", "internet")
            elif event.get("type") == "result":
                if event.get("is_error"):
                    raise _Answered(*self._explain(str(event.get("result") or event.get("subtype"))))
                return (event.get("result") or "").strip()

    async def _interrupt(self) -> bool:
        """Frena el pedido trabado sin cerrar a Claude, para no perder la charla."""
        async def stop():
            order = {"type": "control_request", "request_id": uuid.uuid4().hex, "request": {"subtype": "interrupt"}}
            self.proc.stdin.write((json.dumps(order) + "\n").encode("utf-8"))
            await self.proc.stdin.drain()
            while line := await self.proc.stdout.readline():
                try:
                    if json.loads(line).get("type") == "result":
                        return True
                except ValueError:
                    pass
            return False
        try:
            return self.proc is not None and await asyncio.wait_for(stop(), 5)
        except (OSError, asyncio.TimeoutError):
            return False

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
                reply = await asyncio.wait_for(self._read_reply(), self.timeout)
                self._talked = True
                return reply
            except asyncio.CancelledError:
                await self._kill()
                raise
            except Exception as e:
                error = e
                if isinstance(e, asyncio.TimeoutError):
                    error = BrainError("Claude tardó demasiado.", "saturado" if self._retry else "demora")
                elif not isinstance(e, BrainError):
                    error = BrainError(f"{type(e).__name__}: {e}")
                if error.kind == "limite":
                    error.resets = self._limit.get("resetsAt")
                # Si no se lo puede frenar, descartamos el proceso para que una
                # respuesta atrasada no se mezcle con la siguiente.
                stuck = isinstance(e, asyncio.TimeoutError) or error.kind == "internet"
                if not isinstance(e, _Answered) and not (stuck and await self._interrupt()):
                    await self._kill()
                    error.forgot, self._talked = self._talked, False
                raise error from e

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
