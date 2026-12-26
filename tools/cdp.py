"""Controla Edge sin ventana por el protocolo DevTools, solo con la biblioteca estándar."""
import base64
import json
import os
import pathlib
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request

from run_tests import EDGE

KEYS = {  # nombre: (code, código de tecla, texto que escribe)
    "Tab": ("Tab", 9, ""),
    "Enter": ("Enter", 13, "\r"),
    "Escape": ("Escape", 27, ""),
    " ": ("Space", 32, " "),
    "ArrowDown": ("ArrowDown", 40, ""),
}


class WebSocket:
    """Cliente mínimo: mensajes de texto, sin TLS ni extensiones."""

    def __init__(self, url):
        host, path = url.removeprefix("ws://").split("/", 1)
        name, port = host.split(":")
        self.sock = socket.create_connection((name, int(port)), timeout=30)
        self.file = self.sock.makefile("rb")
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        status = self.file.readline()
        if b" 101 " not in status:
            raise ConnectionError(f"Edge rechazó la conexión: {status!r}")
        while self.file.readline() != b"\r\n":
            pass

    def send(self, text, opcode=1):
        data = text.encode()
        size = len(data)
        if size < 126:
            head = bytes([0x80 | opcode, 0x80 | size])
        elif size < 65536:
            head = bytes([0x80 | opcode, 0x80 | 126]) + struct.pack(">H", size)
        else:
            head = bytes([0x80 | opcode, 0x80 | 127]) + struct.pack(">Q", size)
        # El protocolo obliga al cliente a enmascarar; una máscara de ceros deja los datos igual.
        self.sock.sendall(head + bytes(4) + data)

    def receive(self):
        message = b""
        while True:
            first, second = self._read(2)
            size = second & 0x7F
            if size == 126:
                size, = struct.unpack(">H", self._read(2))
            elif size == 127:
                size, = struct.unpack(">Q", self._read(8))
            data = self._read(size)
            opcode = first & 0x0F
            if opcode == 8:
                raise ConnectionError("Edge cerró la conexión")
            if opcode == 9:
                self.send(data.decode(), opcode=10)
            elif opcode in (0, 1):
                message += data
                if first & 0x80:
                    return message.decode()

    def _read(self, size):
        data = self.file.read(size)
        if len(data) < size:
            raise ConnectionError("Edge cortó la conexión")
        return data

    def close(self):
        self.file.close()
        self.sock.close()


class Browser:
    """Un Edge con perfil nuevo. Se usa con `with`."""

    def __enter__(self):
        self._profile = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self._process = subprocess.Popen(
            [EDGE, "--headless=new", "--disable-gpu", "--no-first-run",
             "--remote-debugging-port=0", f"--user-data-dir={self._profile.name}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._ws = None
        self._last_id = 0
        self._loaded = False
        self._errors = []
        self._accept = False
        self.dialogs = []  # texto de cada diálogo que ha abierto la página
        try:
            self._ws = WebSocket(self._page_url())
            for domain in ("Page", "Runtime", "Network"):
                self._send(f"{domain}.enable")
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        try:
            if self._ws:
                self._send("Browser.close")
        except OSError:
            pass  # Edge puede cerrar la conexión antes de responder.
        finally:
            if self._ws:
                self._ws.close()
            try:
                self._process.wait(5 if self._ws else 0)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
            self._profile.cleanup()

    def _page_url(self):
        port_file = pathlib.Path(self._profile.name) / "DevToolsActivePort"
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                port = port_file.read_text().split()[0]
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as res:
                    targets = json.load(res)
                return next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page")
            except (OSError, IndexError, StopIteration):
                time.sleep(0.1)
        raise TimeoutError("Edge no abrió el puerto de depuración")

    def _send(self, method, **params):
        sent = self._post(method, params)
        while True:
            message = json.loads(self._ws.receive())
            if message.get("id") == sent:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']['message']}")
                return message["result"]
            self._on_event(message)

    def _post(self, method, params):
        """Envía sin esperar la respuesta y devuelve su id."""
        self._last_id += 1
        self._ws.send(json.dumps({"id": self._last_id, "method": method, "params": params}))
        return self._last_id

    def _on_event(self, message):
        method, params = message.get("method"), message.get("params", {})
        if method == "Page.loadEventFired":
            self._loaded = True
        elif method == "Page.javascriptDialogOpening":
            # La página está detenida hasta que se responda, así que no se puede esperar al que llama.
            self.dialogs.append(params["message"])
            self._post("Page.handleJavaScriptDialog", {"accept": self._accept})
        elif method == "Runtime.exceptionThrown":
            details = params["exceptionDetails"]
            self._errors.append(details.get("exception", {}).get("description") or details["text"])
        elif method == "Runtime.consoleAPICalled" and params["type"] == "error":
            self._errors.append(" ".join(
                str(arg.get("value", arg.get("description", ""))) for arg in params["args"]))

    def before_load(self, js):
        """Ejecuta `js` en cada página que se abra, antes que sus propios scripts."""
        self._send("Page.addScriptToEvaluateOnNewDocument", source=js)

    def open(self, url):
        self._loaded = False
        self._send("Page.navigate", url=url)
        while not self._loaded:
            self._on_event(json.loads(self._ws.receive()))

    def eval(self, js):
        result = self._send("Runtime.evaluate", expression=js, awaitPromise=True,
                            returnByValue=True, userGesture=True)
        if "exceptionDetails" in result:
            details = result["exceptionDetails"]
            raise RuntimeError(details.get("exception", {}).get("description") or details["text"])
        return result["result"].get("value")

    def wait(self, js, timeout=20):
        """Espera a que la expresión sea cierta."""
        deadline = time.monotonic() + timeout
        while not self.eval(f"Boolean({js})"):  # un elemento devuelto por valor llega como {}
            if time.monotonic() > deadline:
                raise TimeoutError(f"no se cumplió: {js}")
            time.sleep(0.05)

    def click(self, selector):
        self.press(selector)
        self.release()

    def press(self, selector):
        """Mueve el ratón al centro del elemento y deja el botón pulsado."""
        point = self.eval(f"""(() => {{
            const el = document.querySelector({json.dumps(selector)});
            if (!el) return null;
            el.scrollIntoView({{block: 'center'}});
            const r = el.getBoundingClientRect();
            return {{x: r.x + r.width / 2, y: r.y + r.height / 2}};
        }})()""")
        if not point:
            raise LookupError(f"no existe {selector}")
        self._point = point
        self._send("Input.dispatchMouseEvent", type="mouseMoved", **point)
        self._send("Input.dispatchMouseEvent", type="mousePressed", button="left", clickCount=1, **point)

    def release(self):
        self._send("Input.dispatchMouseEvent", type="mouseReleased", button="left", clickCount=1, **self._point)

    def key(self, name):
        code, number, text = KEYS[name]
        common = {"key": name, "code": code, "windowsVirtualKeyCode": number}
        self._send("Input.dispatchKeyEvent", type="keyDown", text=text, **common)
        self._send("Input.dispatchKeyEvent", type="keyUp", **common)

    def type(self, text):
        """Escribe en el campo con foco, carácter a carácter."""
        for char in text:
            self._send("Input.insertText", text=char)

    def edit(self, command):
        """Ctrl+C o Ctrl+V de verdad: command es "copy" o "paste"."""
        letter = {"copy": "c", "paste": "v"}[command]
        common = {"key": letter, "code": f"Key{letter.upper()}", "windowsVirtualKeyCode": ord(letter.upper()),
                  "modifiers": 2}
        self._send("Input.dispatchKeyEvent", type="rawKeyDown", commands=[command], **common)
        self._send("Input.dispatchKeyEvent", type="keyUp", **common)

    def viewport(self, width, height):
        # Con mobile=True el ancho de la ventana crecería con el contenido y taparía desbordamientos.
        self._send("Emulation.setDeviceMetricsOverride",
                   width=width, height=height, deviceScaleFactor=1, mobile=False)

    def scheme(self, name):
        self._send("Emulation.setEmulatedMedia",
                   features=[{"name": "prefers-color-scheme", "value": name}])

    def block_api(self, on):
        self._send("Network.setBlockedURLs", urls=["*api.dofusdu.de*"] if on else [])

    def answer_dialogs(self, accept):
        """Respuesta a los próximos diálogos; sin llamarlo se cancelan."""
        self._accept = accept

    def downloads_to(self, directory):
        self._send("Page.setDownloadBehavior", behavior="allow", downloadPath=str(directory))

    def set_file(self, selector, path):
        """Elige un archivo en un input de tipo file, como haría el selector del sistema."""
        root = self._send("DOM.getDocument")["root"]["nodeId"]
        node = self._send("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
        if not node:
            raise LookupError(f"no existe {selector}")
        self._send("DOM.setFileInputFiles", files=[str(path)], nodeId=node)

    def screenshot(self, path):
        data = self._send("Page.captureScreenshot", format="png")["data"]
        pathlib.Path(path).write_bytes(base64.b64decode(data))

    @property
    def errors(self):
        self.eval("0")  # recoge los eventos pendientes
        return list(self._errors)
