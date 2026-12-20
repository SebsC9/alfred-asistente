"""
Los signos vitales de la PC para la pantalla: procesador, memoria, placa de
video, discos y red. Solo se leen mientras la página está abierta.
"""

import os
import shutil
import subprocess
import threading
import time

import psutil

GB = 1024 ** 3


class Stats:
    def __init__(self):
        self._lock = threading.Lock()
        self._last, self._at = {}, 0.0
        self._net = None
        self._top, self._top_at = [], 0.0
        self._smi = shutil.which("nvidia-smi")
        psutil.cpu_percent(percpu=True)  # la primera lectura siempre da 0

    def _gpu(self):
        if not self._smi:
            return None
        try:
            out = subprocess.run(
                [self._smi, "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=3, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.splitlines()[0].split(", ")
            return {"name": out[0].replace("NVIDIA GeForce ", ""), "load": float(out[1]),
                    "used": float(out[2]) / 1024, "total": float(out[3]) / 1024,
                    "temp": float(out[4]), "watts": float(out[5])}
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            return None

    def _network(self):
        now, n = time.monotonic(), psutil.net_io_counters()
        previous, self._net = self._net, (now, n.bytes_recv, n.bytes_sent)
        if not previous:
            return {"down": 0, "up": 0}
        seconds = max(now - previous[0], 0.1)
        return {"down": max(0, n.bytes_recv - previous[1]) / seconds, "up": max(0, n.bytes_sent - previous[2]) / seconds}

    def _programs(self):
        """Los cinco programas que más memoria usan. Es lento: cada 10 segundos."""
        if time.monotonic() - self._top_at > 10:
            total = {}
            for p in psutil.process_iter(["name", "memory_info"]):
                if p.info["memory_info"] and p.info["name"]:
                    name = os.path.splitext(p.info["name"])[0]
                    total[name] = total.get(name, 0) + p.info["memory_info"].rss
            self._top = [{"name": k, "gb": v / GB} for k, v in sorted(total.items(), key=lambda x: -x[1])[:5]]
            self._top_at = time.monotonic()
        return self._top

    @staticmethod
    def _disks():
        disks = []
        for part in psutil.disk_partitions():
            if "fixed" not in part.opts:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            disks.append({"name": part.device.rstrip("\\"), "free": usage.free / GB, "total": usage.total / GB})
        return disks

    def read(self) -> dict:
        # Con varias pestañas abiertas se comparte la misma lectura.
        with self._lock:
            if time.monotonic() - self._at > 1.5:
                cores, ram = psutil.cpu_percent(percpu=True), psutil.virtual_memory()
                self._last = {
                    "cpu": sum(cores) / len(cores), "cores": cores,
                    "ram": {"used": (ram.total - ram.available) / GB, "total": ram.total / GB},
                    "gpu": self._gpu(), "net": self._network(), "disks": self._disks(),
                    "top": self._programs(), "uptime": time.time() - psutil.boot_time(),
                }
                self._at = time.monotonic()
            return self._last

    def summary(self) -> str:
        """Una línea para que Alfred pueda contestar cómo está la PC."""
        # Usa la última lectura de la pantalla: releer demoraría la respuesta.
        s = self._last or self.read()
        text = f"Estado de la PC: procesador {s['cpu']:.0f}%, memoria {s['ram']['used']:.1f} de {s['ram']['total']:.0f} GB"
        if s["gpu"]:
            g = s["gpu"]
            text += f", placa de video {g['load']:.0f}% a {g['temp']:.0f} grados con {g['used']:.1f} de {g['total']:.0f} GB"
        return text + "".join(f", disco {d['name']} {d['free']:.0f} GB libres" for d in s["disks"]) + "."
