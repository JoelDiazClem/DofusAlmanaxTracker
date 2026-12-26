"""Ejecuta las pruebas de index.html?test en Edge sin ventana."""
import html
import pathlib
import re
import subprocess
import sys
import tempfile

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
INDEX = pathlib.Path(__file__).resolve().parent.parent / "index.html"


def main():
    url = INDEX.as_uri() + "?test"
    # Edge puede tardar en soltar archivos del perfil al cerrarse.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        dom = subprocess.run(
            [EDGE, "--headless=new", "--disable-gpu", "--no-first-run",
             f"--user-data-dir={profile}", "--virtual-time-budget=10000",
             "--dump-dom", url],
            capture_output=True, encoding="utf-8", errors="replace", timeout=60,
        ).stdout
    sys.stdout.reconfigure(encoding="utf-8")
    block = re.search(r'<pre id="test-out">(.*?)</pre>', dom, re.DOTALL)
    out = html.unescape(block.group(1)).strip() if block else ""
    print(out or "No hay salida de pruebas: revisa errores de sintaxis en index.html")
    summary = re.search(r"^TESTS passed=\d+ failed=(\d+)$", out, re.MULTILINE)
    return 0 if summary and summary.group(1) == "0" else 1


if __name__ == "__main__":
    sys.exit(main())
