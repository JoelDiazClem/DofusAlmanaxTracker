"""Comprueba index.html en Edge como lo usaría una persona: python tools/e2e.py [nombre]"""
import datetime
import json
import pathlib
import sys
import tempfile
import traceback

from cdp import Browser
from run_tests import INDEX

URL = INDEX.as_uri()
PREFIX = "almanax-tracker:"
SHOTS = pathlib.Path(tempfile.mkdtemp(prefix="almanax-e2e-"))
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
SUBTYPES = ["equipment", "consumables", "resources", "quest", "resources"]
NAMES = ["Anillo", "Poción", "Trigo", "Sello", "Colmillo desportillado de jabalí de las llanuras"]
ICON = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='32' height='32'>"
        "<rect width='32' height='32' fill='gray'/></svg>")


def equal(actual, expected, what):
    if actual != expected:
        raise AssertionError(f"{what}: esperado {expected!r}, obtenido {actual!r}")


def synthetic_years():
    years = {2026: {}, 2027: {}}
    first = datetime.date(2026, 1, 1)
    for index in range(730):
        date = first + datetime.timedelta(index)
        item = 1 + index % 5
        # El objeto 5 lleva un icono roto para probar que el hueco se conserva.
        years[date.year][date.isoformat()] = {
            "date": date.isoformat(), "id": item, "name": NAMES[item - 1],
            "subtype": SUBTYPES[item - 1], "icon": ICON if item != 5 else "data:,", "qty": item}
    return years


def seed(b, extra={}):
    """Guarda datos sintéticos y abre la aplicación. `extra` añade o sustituye claves, sin prefijo."""
    values = {f"year:{year}": days for year, days in synthetic_years().items()} | extra
    # Con ?test la aplicación no arranca, así que no pide nada ni pisa lo sembrado.
    b.open(URL + "?test")
    for key, value in values.items():
        text = value if isinstance(value, str) else json.dumps(value)
        b.eval(f"localStorage.setItem({json.dumps(PREFIX + key)}, {json.dumps(text)})")
    b.open(URL)


def text(b, selector):
    return b.eval(f"document.querySelector({json.dumps(selector)}).textContent.trim()")


def disabled(b):
    return b.eval("['prev', 'next'].map(id => document.getElementById(id).disabled)")


def choose_year(b, year):
    b.eval(f"""(() => {{ const s = document.querySelector('#year'); s.value = '{year}';
        s.dispatchEvent(new Event('change', {{bubbles: true}})); }})()""")


def check_calendar(b):
    b.block_api(True)
    b.viewport(1280, 800)
    seed(b)
    today = datetime.date.today()
    start = min(max(today, datetime.date(2026, 1, 1)), datetime.date(2027, 12, 31))
    title = f"{MONTHS[start.month - 1]} de {start.year}"
    equal(text(b, "#month-title").lower(), title, "mes inicial")
    if start == today:
        equal(b.eval("[...document.querySelectorAll('.day')].filter(d => /Hoy/.test(d.textContent))"
                     ".map(d => d.dataset.date)"), [today.isoformat()], "celda de hoy")

    choose_year(b, 2026)
    equal(b.eval("document.querySelector('#year').value"), "2026", "año elegido")
    while not b.eval("document.querySelector('#prev').disabled"):
        b.click("#prev")
    equal(text(b, "#month-title").lower(), "enero de 2026", "primer mes")
    equal(disabled(b), [True, False], "botones en enero de 2026")

    for month in range(1, 13):
        first = datetime.date(2026, month, 1)
        days = (datetime.date(2026 + month // 12, month % 12 + 1, 1) - first).days
        equal(b.eval("document.querySelectorAll('.day').length"), days, f"días del mes {month}")
        column = b.eval("""(() => {
            const grid = document.querySelector('#grid').getBoundingClientRect();
            const day = document.querySelector('.day').getBoundingClientRect();
            return Math.round((day.left - grid.left) / (grid.width / 7)); })()""")
        equal(column, first.weekday(), f"columna del día 1 del mes {month}")
        if month < 12:
            b.click("#next")

    b.click("#next")
    equal(text(b, "#month-title").lower(), "enero de 2027", "siguiente a diciembre")
    equal(b.eval("document.querySelector('#year').value"), "2027", "año tras avanzar")
    b.click("#prev")
    equal(text(b, "#month-title").lower(), "diciembre de 2026", "anterior a enero")
    choose_year(b, 2027)
    equal(text(b, "#month-title").lower(), "diciembre de 2027", "cambio de año")
    equal(disabled(b), [False, True], "botones en diciembre de 2027")

    b.click("#today")
    equal(text(b, "#month-title").lower(), title, "vuelta a hoy")

    # 1 de enero de 2026 es el índice 0; el día 5 lleva el objeto 5, sin icono válido.
    seed(b, {"chars": "3", "marks": {f"{start:%Y-%m}-01": {"id": 1, "qty": 1}}})
    choose_year(b, 2026)
    while not b.eval("document.querySelector('#prev').disabled"):
        b.click("#prev")
    cell = "[data-date='2026-01-02']"
    equal([text(b, f"{cell} {part}") for part in (".name", ".qty", ".type", "label")],
          ["Poción", "×6", "Consumible", "Comprado"], "contenido de una celda")
    equal(text(b, "[data-date='2026-01-04'] .type"), "Otro", "tipo desconocido")
    broken = "document.querySelector('[data-date=\"2026-01-05\"] img')"
    b.wait(f"getComputedStyle({broken}).visibility === 'hidden'")
    equal(b.eval(f"{broken}.getBoundingClientRect().width"), 32, "hueco del icono roto")


def check_states(b):
    message = "document.querySelector('#status').textContent"
    b.viewport(1280, 800)
    b.block_api(True)
    b.open(URL)
    b.wait(f"{message}.includes('No se han podido cargar los datos de')")
    year = b.eval("document.querySelector('#year').value")
    equal(text(b, "#status p"), f"No se han podido cargar los datos de {year}. Comprueba tu conexión.",
          "texto de error")
    equal(text(b, "#status button"), "Reintentar", "botón de error")
    equal(b.eval("document.querySelectorAll('.day').length"), 0, "días con error")
    b.screenshot(SHOTS / "error.png")

    b.eval("window.fetch = () => new Promise(() => {}); 0")
    b.click("#status button")
    equal(text(b, "#status"), f"Cargando el calendario de {year}…", "texto de carga")
    b.screenshot(SHOTS / "carga.png")

    b.open(URL)
    b.wait("document.querySelector('#status button')")
    b.block_api(False)
    b.click("#status button")
    b.wait("document.querySelectorAll('.day .name').length > 0")
    equal(text(b, "#status"), "", "estado tras cargar")

    years = synthetic_years()
    del years[2026]["2026-01-01"]
    b.block_api(True)
    seed(b, {"year:2026": years[2026]})
    choose_year(b, 2026)
    while not b.eval("document.querySelector('#prev').disabled"):
        b.click("#prev")
    equal("Sin datos todavía" in text(b, "[data-date='2026-01-01']"), True, "día sin datos")
    equal(b.eval("document.querySelectorAll('.day .name').length"), 30, "días con datos sin conexión")


LAYOUT = """(() => ({
    columns: getComputedStyle(document.querySelector('#grid')).gridTemplateColumns.split(' ').length,
    overflow: document.documentElement.scrollWidth - innerWidth,
    spilled: [...document.querySelectorAll('.day *')].filter(e => {
        const box = e.getBoundingClientRect(), day = e.closest('.day').getBoundingClientRect();
        return box.left < day.left || box.right > day.right || e.scrollWidth > e.clientWidth + 1 && e.offsetWidth > 1 && e.clientWidth;
    }).map(e => e.className || e.tagName),
    short: [...document.querySelectorAll('button, label, select')]
        .filter(e => e.offsetParent && e.getBoundingClientRect().height < 44)
        .map(e => e.id || e.className || e.textContent),
}))()"""

CONTRAST = """(() => {
    const css = getComputedStyle(document.documentElement);
    const light = name => {
        const hex = css.getPropertyValue(name).trim().slice(1);
        const [r, g, b] = [0, 2, 4].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
            .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const out = {};
    for (const text of ['--text', '--muted', '--accent', '--warn'])
        for (const back of ['--bg', '--surface']) {
            const [hi, lo] = [light(text), light(back)].sort((a, b) => b - a);
            out[text + ' ' + back] = (hi + 0.05) / (lo + 0.05);
        }
    return out;
})()"""


def check_layout(b):
    b.block_api(True)
    seed(b, {"chars": "999"})  # las cantidades más largas posibles
    backgrounds = []
    for scheme in ("light", "dark"):
        b.scheme(scheme)
        for width, columns in ((1280, 7), (900, 7), (360, 1)):
            b.viewport(width, 800)
            where = f"{width} {scheme}"
            layout = b.eval(LAYOUT)
            equal(layout["columns"], columns, f"columnas a {where}")
            if layout["overflow"] > 0:
                raise AssertionError(f"desborda {layout['overflow']} px a {where}")
            equal(layout["spilled"], [], f"contenido fuera de su celda a {where}")
            equal(layout["short"], [], f"controles de menos de 44 px a {where}")
            b.screenshot(SHOTS / f"calendario-{width}-{scheme}.png")
        low = {pair: ratio for pair, ratio in b.eval(CONTRAST).items() if not ratio >= 4.5}
        equal(low, {}, f"contraste en {scheme}")
        backgrounds.append(b.eval("getComputedStyle(document.body).backgroundColor"))
    equal(len(set(backgrounds)), 2, "fondos distintos por tema")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    checks = {name.removeprefix("check_"): fn for name, fn in globals().items()
              if name.startswith("check_")}
    if len(sys.argv) > 1:
        if sys.argv[1] not in checks:
            sys.exit(f"No existe esa comprobación. Hay: {', '.join(checks)}")
        checks = {sys.argv[1]: checks[sys.argv[1]]}
    failed = False
    for name, check in checks.items():
        try:
            with Browser() as b:
                check(b)
                equal(b.errors, [], "errores de consola")
            print(f"OK {name}")
        except Exception as err:
            failed = True
            line = traceback.extract_tb(err.__traceback__)
            at = next((f.lineno for f in reversed(line) if f.filename == __file__), "?")
            print(f"FAIL {name} (línea {at}): {err}")
    print(f"Capturas: {SHOTS}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
