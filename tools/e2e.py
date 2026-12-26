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

    # La página sigue abierta y cambia el día.
    other = f"{start:%Y-%m}-{1 if start.day != 1 else 2:02}"
    b.eval(f"window.today = () => '{other}'; document.dispatchEvent(new Event('visibilitychange'))")
    equal(b.eval("[...document.querySelectorAll('.is-today')].map(d => d.dataset.date)"), [other],
          "hoy al volver a la página")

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


def seeded_day(qty):
    """Primera fecha con esa cantidad en el mes con el que abre la aplicación."""
    start = min(max(datetime.date.today(), datetime.date(2026, 1, 1)), datetime.date(2027, 12, 31))
    return next(date for date, day in synthetic_years()[start.year].items()
                if date.startswith(f"{start:%Y-%m}") and day["qty"] == qty)


def cell(date, part=""):
    return f"[data-date='{date}'] {part}".strip()


def stored_marks(b):
    return b.eval(f"JSON.parse(localStorage.getItem('{PREFIX}marks') || '{{}}')")


def is_bought(b, date):
    """Clase, casilla y tachado tienen que decir lo mismo."""
    signs = b.eval(f"""(() => {{
        const day = document.querySelector({json.dumps(cell(date))});
        return [day.classList.contains('is-bought'), day.querySelector('.bought').checked,
            getComputedStyle(day.querySelector('.name')).textDecorationLine.includes('line-through')];
    }})()""")
    if len(set(signs)) != 1:
        raise AssertionError(f"{date}: clase, casilla y tachado no coinciden: {signs}")
    return signs[0]


def pasted(b):
    """Pega en un campo temporal y devuelve lo pegado."""
    b.eval("""(() => { const i = document.createElement('input'); i.id = 'paste-here';
        document.body.append(i); i.focus(); })()""")
    b.edit("paste")
    return b.eval("""(() => { const i = document.querySelector('#paste-here'), text = i.value;
        i.remove(); return text; })()""")


def check_copy(b):
    b.block_api(True)
    b.viewport(1280, 800)
    seed(b)
    first, second, third, fourth = (seeded_day(qty) for qty in (2, 5, 3, 4))
    note = "document.querySelector('.copied')"

    b.click(cell(first, ".name"))
    b.wait(note)
    equal(text(b, cell(first, ".copied")), "Copiado", "aviso junto al nombre")
    equal(text(b, "#live"), "Copiado", "aviso para lectores de pantalla")
    b.screenshot(SHOTS / "copiado.png")
    equal(pasted(b), "Poción", "nombre pegado")
    b.wait(f"!{note}", timeout=4)

    b.eval("navigator.clipboard.writeText = () => Promise.reject(new Error('denegado')); 0")
    b.click(cell(second, ".name"))
    b.wait(note)
    equal(text(b, cell(second, ".copied")), "Copiado", "aviso del método alternativo")
    equal(b.eval("document.activeElement.className"), "name", "foco tras el método alternativo")
    equal(b.eval("document.querySelectorAll('textarea').length"), 0, "textarea temporal retirado")
    equal(pasted(b), NAMES[4], "nombre pegado con el método alternativo")
    equal(b.eval(f"copyName('x', document.querySelector({json.dumps(cell(second, '.name'))}))"),
          "fallback", "método usado")

    b.eval("document.execCommand = () => false; 0")
    b.click(cell(third, ".name"))
    b.wait(f"{note}?.textContent.includes('Pulsa Ctrl+C')")
    equal(text(b, cell(third, ".copied")), "Pulsa Ctrl+C para copiar", "aviso manual")
    equal(b.eval("getSelection().toString()"), "Trigo", "nombre seleccionado")
    b.screenshot(SHOTS / "copiar-a-mano.png")
    b.edit("copy")
    equal(pasted(b), "Trigo", "nombre copiado a mano")

    b.open(URL)
    b.eval(f"document.querySelector({json.dumps(cell(fourth, '.name'))}).focus()")
    b.key("Enter")
    b.wait(note)
    equal(pasted(b), "Sello", "nombre copiado con el teclado")


def check_marks(b):
    b.block_api(True)
    b.viewport(1280, 800)
    seed(b)
    date, box = seeded_day(3), cell(seeded_day(3), ".bought")
    equal(is_bought(b, date), False, "sin marcar al empezar")
    b.click(box)
    equal(is_bought(b, date), True, "marcado")
    equal(stored_marks(b), {date: {"id": 3, "qty": 3}}, "marca guardada")
    b.screenshot(SHOTS / "marcado.png")
    b.open(URL)
    equal(is_bought(b, date), True, "marcado tras recargar")
    b.click(box)
    b.open(URL)
    equal(is_bought(b, date), False, "desmarcado tras recargar")

    b.eval(f"document.querySelector({json.dumps(cell(date, '.name'))}).focus()")
    b.key("Tab")
    focused = f"document.activeElement === document.querySelector({json.dumps(box)})"
    equal(b.eval(focused), True, "Tab llega a la casilla")
    for expected in (True, False):
        b.key(" ")
        equal(is_bought(b, date), expected, "Espacio cambia la casilla")
        equal(b.eval(focused), True, "el foco sigue en la casilla")


def type_chars(b, value):
    b.eval(f"""(() => {{ const i = document.querySelector('#chars'); i.focus(); i.value = '{value}';
        i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()""")


def check_chars(b):
    b.block_api(True)
    b.viewport(1280, 800)
    marked, qty = seeded_day(4), cell(seeded_day(2), ".qty")
    seed(b, {"marks": {marked: {"id": 4, "qty": 4}}})
    equal(b.eval("document.querySelector('#chars').value"), "1", "personajes por defecto")
    equal(text(b, "#chars-hint"), "Cambiar el número no desmarca lo ya comprado.", "aclaración")
    type_chars(b, "3")
    equal(text(b, qty), "×6", "cantidad para 3")
    for value in ("0", "", "2.5", "1000"):
        type_chars(b, value)
        equal(text(b, qty), "×6", f"cantidad tras escribir {value!r}")
    b.eval("document.querySelector('#chars').dispatchEvent(new Event('change', {bubbles: true}))")
    equal(b.eval("document.querySelector('#chars').value"), "3", "el campo vuelve al último válido")
    b.open(URL)
    equal(b.eval("document.querySelector('#chars').value"), "3", "personajes tras recargar")
    equal(text(b, qty), "×6", "cantidad tras recargar")
    equal(is_bought(b, marked), True, "la marca sigue")


def check_two_tabs(b):
    b.block_api(True)
    b.viewport(1280, 800)
    seed(b)
    dates = [seeded_day(qty) for qty in (1, 2, 3)]
    marks = [{date: {"id": n, "qty": n}} for n, date in enumerate(dates, 1)]

    def other_tab(key, value, notify=True):
        b.eval(f"localStorage.setItem('{PREFIX}{key}', {json.dumps(json.dumps(value))})")
        if notify:
            b.eval(f"dispatchEvent(new StorageEvent('storage', {{key: '{PREFIX}{key}'}}))")

    other_tab("marks", marks[0])
    equal(is_bought(b, dates[0]), True, "marca de la otra pestaña")
    b.click(cell(dates[1], ".bought"))
    equal(stored_marks(b), marks[0] | marks[1], "las dos marcas guardadas")
    # El aviso de la otra pestaña puede no haber llegado todavía.
    other_tab("marks", marks[0] | marks[2], notify=False)
    b.click(cell(dates[1], ".bought"))
    b.click(cell(dates[1], ".bought"))
    equal(stored_marks(b), marks[0] | marks[1] | marks[2], "marca sin aviso previo conservada")
    other_tab("chars", 4)
    equal(b.eval("document.querySelector('#chars').value"), "4", "personajes de la otra pestaña")
    equal(text(b, cell(dates[1], ".qty")), "×8", "cantidad con esos personajes")


def check_update(b):
    b.block_api(True)
    b.viewport(1280, 800)
    marked, later = seeded_day(2), seeded_day(3)
    year = int(marked[:4])
    seed(b, {"marks": {marked: {"id": 2, "qty": 2}}})
    done = "!document.querySelector('#update').disabled"
    names = "[...document.querySelectorAll('.name')].map(n => n.textContent)"
    before = b.eval(names)

    b.click("#update")
    b.wait(done)
    equal(text(b, "#update-status p"),
          "No se han podido actualizar los datos. Se conservan los anteriores.", "error al actualizar")
    equal(text(b, "#update-status button"), "Reintentar", "botón de reintento")
    equal(b.eval(names), before, "nombres tras el error")
    equal(is_bought(b, marked), True, "marca tras el error")
    equal(b.eval("document.activeElement.id"), "update", "foco tras el error")
    b.screenshot(SHOTS / "actualizar-error.png")

    # Respuesta retenida que solo cambia el día marcado: lo que se marque mientras tanto se conserva.
    day = {"date": marked, "tribute": {"quantity": 7, "item": {
        "ankama_id": 99, "name": "Nuevo", "subtype": "resources", "image_urls": {"icon": ICON}}}}
    b.eval(f"""window.realFetch = fetch; window.fetch = () => new Promise(done => {{
        window.answer = () => done(new Response({json.dumps(json.dumps([day]))})); }}); 0""")
    b.click("#update-status button")
    equal(text(b, "#update-status"), "Actualizando…", "texto mientras actualiza")
    equal(b.eval("document.querySelector('#update').disabled"), True, "botón desactivado")
    b.click(cell(later, ".bought"))
    b.eval("answer()")
    b.wait(done)
    equal(text(b, "#update-status"), "Datos actualizados.", "texto al terminar")
    equal(text(b, cell(marked, ".name")), "Nuevo", "dato nuevo")
    equal(stored_marks(b), {later: {"id": 3, "qty": 3}}, "solo se quita la marca que cambió")
    spanish = f"{int(marked[8:])} de {MONTHS[int(marked[5:7]) - 1]} de {year}"
    equal(text(b, "#notice p"), "Se ha quitado la marca de estas fechas porque cambió el objeto o la "
          f"cantidad: {spanish}", "aviso de marcas quitadas")
    b.screenshot(SHOTS / "marca-quitada.png")
    equal(text(b, "#notice button"), "Entendido", "botón del aviso")
    b.click("#notice button")
    equal(b.eval("document.querySelector('#notice').hidden"), True, "aviso cerrado")

    # Con la API real, cuyos objetos no son los sembrados.
    b.eval("window.fetch = realFetch; 0")
    b.block_api(False)
    b.click("#update")
    b.wait(done)
    equal(text(b, "#update-status"), "Datos actualizados.", "actualización real")
    equal(is_bought(b, later), False, "marca de un objeto que ya no toca")
    equal(b.eval("document.querySelector('#notice').hidden"), False, "aviso con la API real")

    # Un año guardado que no concuerda con las marcas también avisa al abrir.
    b.block_api(True)
    seed(b, {"marks": {marked: {"id": 50, "qty": 2}}})
    equal(stored_marks(b), {}, "marca que no concuerda al abrir")
    equal(spanish in text(b, "#notice"), True, "aviso al abrir")


def check_storage_warning(b):
    b.block_api(True)
    b.viewport(1280, 800)
    seed(b)
    equal(b.eval("document.querySelector('#storage-warning').hidden"), True, "sin aviso si todo va bien")
    seed(b, {"marks": "{roto"})
    equal(b.eval("document.querySelector('#storage-warning').offsetHeight > 0"), True, "aviso visible")
    equal(text(b, "#storage-warning"), "No se han podido leer las marcas guardadas. Se ha conservado una "
          "copia en el almacenamiento del navegador.", "texto de marcas rotas")
    b.screenshot(SHOTS / "marcas-rotas.png")

    seed(b, {"marks": {}})
    date = seeded_day(2)
    b.eval("Storage.prototype.setItem = () => { throw new Error('lleno'); }; 0")
    b.click(cell(date, ".bought"))
    equal(is_bought(b, date), True, "la marca vale mientras la página siga abierta")
    equal(text(b, "#storage-warning"), "El navegador no permite guardar. Las marcas se perderán al cerrar "
          "la página.", "texto sin almacenamiento")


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
