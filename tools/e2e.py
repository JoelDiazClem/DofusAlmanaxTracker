"""Comprueba index.html en Edge como lo usaría una persona: python tools/e2e.py [nombre]"""
import datetime
import json
import pathlib
import sys
import tempfile
import time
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


OFFLINE = "Comprueba tu conexión. Si funciona, prueba más tarde."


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
    values = {f"year:{year}": days for year, days in synthetic_years().items()}
    # Objetos ya comprobados: sin esto se pedirían sus nombres al abrir.
    values |= {"names-2": {item: None for item in (1, 2, 3, 5)}}
    # Años nuevos ya buscados hoy: sin esto se pediría 2028 al abrir.
    values |= {"years-checked": datetime.date.today().isoformat()} | extra
    # Con ?test la aplicación no arranca, así que no pide nada ni pisa lo sembrado.
    b.open(URL + "?test")
    for key, value in values.items():
        text = value if isinstance(value, str) else json.dumps(value)
        b.eval(f"localStorage.setItem({json.dumps(PREFIX + key)}, {json.dumps(text)})")
    b.open(URL)


NEW_ITEM = {"ankama_id": 99, "name": "Nuevo", "subtype": "resources"}


def answer_api(b, days, items=(NEW_ITEM,)):
    """Sustituye la red: `days` para el almanax e `items` para las listas de objetos (None: fallan)."""
    b.eval(f"""window.asked = []; window.fetch = async url => {{
        asked.push(url);
        const body = url.includes('/items/') ? {json.dumps(items and {"items": items})} : {json.dumps(days)};
        return new Response(JSON.stringify(body), {{status: body ? 200 : 500}}); }}; 0""")


def text(b, selector):
    return b.eval(f"document.querySelector({json.dumps(selector)}).textContent.trim()")


def disabled(b):
    return b.eval("['prev', 'next'].map(id => document.getElementById(id).disabled)")


def choose_year(b, year):
    b.eval(f"""(() => {{ const s = document.querySelector('#year'); s.value = '{year}';
        s.dispatchEvent(new Event('change', {{bubbles: true}})); }})()""")


def choose_month(b, month):
    b.eval(f"""(() => {{ const s = document.querySelector('#month'); s.value = '{month - 1}';
        s.dispatchEvent(new Event('change', {{bubbles: true}})); }})()""")


def check_calendar(b):
    b.block_api(True)
    b.viewport(1280, 800)
    seed(b)
    today = datetime.date.today()
    start = min(max(today, datetime.date(2026, 1, 1)), datetime.date(2027, 12, 31))
    title = f"{MONTHS[start.month - 1].capitalize()} {start.year}"
    equal(text(b, "#month-title"), title, "mes inicial")
    if start == today:
        equal(b.eval("[...document.querySelectorAll('.day')].filter(d => /Hoy/.test(d.textContent))"
                     ".map(d => d.dataset.date)"), [today.isoformat()], "celda de hoy")

    choose_year(b, 2026)
    equal(b.eval("document.querySelector('#year').value"), "2026", "año elegido")
    while not b.eval("document.querySelector('#prev').disabled"):
        b.click("#prev")
    equal(text(b, "#month-title"), "Enero 2026", "primer mes")
    equal(disabled(b), [True, False], "botones en enero de 2026")

    for month in range(1, 13):
        first = datetime.date(2026, month, 1)
        days = (datetime.date(2026 + month // 12, month % 12 + 1, 1) - first).days
        equal(b.eval("document.querySelectorAll('.day:not(.is-adjacent)').length"), days, f"días del mes {month}")
        column = b.eval("""(() => {
            const grid = document.querySelector('#grid').getBoundingClientRect();
            const day = document.querySelector('.day:not(.is-adjacent)').getBoundingClientRect();
            return Math.round((day.left - grid.left) / (grid.width / 7)); })()""")
        equal(column, first.weekday(), f"columna del día 1 del mes {month}")
        if month < 12:
            b.click("#next")

    b.click("#next")
    equal(text(b, "#month-title"), "Enero 2027", "siguiente a diciembre")
    equal(b.eval("document.querySelector('#year').value"), "2027", "año tras avanzar")
    b.click("#prev")
    equal(text(b, "#month-title"), "Diciembre 2026", "anterior a enero")
    choose_year(b, 2027)
    equal(text(b, "#month-title"), "Diciembre 2027", "cambio de año")
    equal(disabled(b), [False, True], "botones en diciembre de 2027")

    b.click("#today")
    equal(text(b, "#month-title"), title, "vuelta a hoy")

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


def check_month_menu(b):
    """El mes y el año del título abren cada uno su lista y saltan al elegido."""
    b.block_api(True)
    seed(b)
    choose_year(b, 2027)
    equal(b.eval("[...document.querySelectorAll('#month option')].map(o => o.textContent)"),
          [month.capitalize() for month in MONTHS], "meses")
    equal(b.eval("document.querySelector('h2#month-title') && !document.querySelector('#month-title select')"),
          True, "el título sigue siendo un encabezado con solo su texto")
    choose_month(b, 12)
    equal(text(b, "#month-title"), "Diciembre 2027", "salto a diciembre")
    equal(disabled(b), [False, True], "botones tras saltar a diciembre")
    choose_month(b, 3)
    equal(text(b, "#month-title"), "Marzo 2027", "salto a marzo")
    equal(b.eval("document.querySelector('.day:not(.is-adjacent)').dataset.date"), "2027-03-01", "días de marzo")
    b.click("#next")
    equal(b.eval("document.querySelector('#month').value"), "3", "la lista sigue a «Siguiente»")
    choose_year(b, 2026)
    equal(text(b, "#month-title"), "Abril 2026", "el año conserva el mes")
    b.click("#today")
    equal(b.eval("document.querySelector('#month').value === String(state.month)"), True, "la lista sigue a «Hoy»")

    equal(b.eval("[...document.querySelectorAll('select')].map(s => [s.id, s.getAttribute('aria-label')])"),
          [["month", "Ir al mes"], ["year", "Ir al año"]], "un solo selector de mes y otro de año, con nombre")
    equal(b.eval("[...document.querySelectorAll('#year option')].map(o => o.textContent)"), ["2026", "2027"], "años")

    choose_year(b, 2026)
    choose_month(b, 4)
    b.key("Escape")  # el foco solo se señala a quien usa el teclado
    for name, title in (("month", "Mayo 2026"), ("year", "Mayo 2027")):
        b.eval(f"document.querySelector('#{name}').focus()")
        equal(b.eval(f"getComputedStyle(document.querySelector('.pick.{name}')).outlineStyle"), "solid", f"foco de {name}")
        b.key("Enter")
        b.wait(f"document.querySelector('#{name}').matches(':open')")
        b.key("ArrowDown")
        b.key("Enter")
        b.wait(f"document.querySelector('#month-title').textContent === '{title}'")
        equal(b.eval("document.activeElement.id"), name, "el foco no se pierde al cambiar con el teclado")

    for scheme in ("light", "dark"):
        b.scheme(scheme)
        for width in (1280, 390, 320):
            b.viewport(width, 844)
            where = f"{width} {scheme}"
            widths = set()
            for month in (5, 9):  # el nombre más corto y el más largo
                choose_month(b, month)
                boxes = b.eval("""['month', 'year'].map(id => {
                    const pick = document.querySelector('.pick.' + id), box = pick.getBoundingClientRect();
                    const range = document.createRange();
                    range.selectNodeContents(pick);
                    const words = range.getBoundingClientRect();
                    const at = x => document.elementFromPoint(x, (box.top + box.bottom) / 2)?.id;
                    return {left: box.left, right: box.right, top: box.top, tall: box.height >= 44,
                        hits: [at(box.left + 2), at(words.left + 2), at(box.right - 4)],
                        fits: words.left >= box.left && words.right <= box.right - 24 && words.height < 40,
                        cursor: getComputedStyle(document.querySelector('#' + id)).cursor}; })""")
                equal(boxes[0]["top"], boxes[1]["top"], f"mes y año en la misma línea a {where}")
                equal(boxes[0]["right"] < boxes[1]["left"], True, f"mes y año separados a {where}")
                widths.add(tuple(box.pop("right") - box.pop("left") for box in boxes))
                for name, box in zip(("month", "year"), boxes):
                    del box["top"]
                    equal(box, {"tall": True, "hits": [name] * 3, "fits": True, "cursor": "pointer"},
                          f"{name} del título en el mes {month} a {where}")
            equal(len(widths), 1, f"ancho constante a {where}")
            equal(b.eval("document.documentElement.scrollWidth <= innerWidth"), True, f"sin desbordar a {where}")
            b.screenshot(SHOTS / f"mes-{width}-{scheme}.png")
    for name in ("month", "year"):
        b.click(f"#{name}")
        b.wait(f"document.querySelector('#{name}').matches(':open')")
        b.key("Escape")
        b.wait(f"!document.querySelector('#{name}').matches(':open')")



def check_done_months(b):
    """En la lista de meses, uno comprado entero se ve como un objeto comprado."""
    b.block_api(True)
    done = """[...document.querySelectorAll('#month option')].filter(o => o.matches('.is-bought')).map(o => o.textContent)"""
    january, february = dates_between("2027-01-01", "2027-01-31"), dates_between("2027-02-01", "2027-02-28")
    some = {date: day for date, day in synthetic_years()[2027].items() if date < "2027-02-15"}
    b.viewport(1280, 800)
    seed(b, {"year:2027": some, "marks": marks_for(january + february[:13])})
    open_month(b, 2027, 2)
    equal(b.eval(done), ["Enero, completado"], "solo enero; los meses sin datos no cuentan")
    b.click(cell("2027-02-14", ".bought"))
    equal(b.eval(done), ["Enero, completado", "Febrero, completado"], "febrero con todos sus días con datos")
    b.click(cell("2027-02-14", ".bought"))
    equal(b.eval(done), ["Enero, completado"], "febrero otra vez a medias")
    b.click("#mark-month")
    equal(b.eval(done), ["Enero, completado", "Febrero, completado"], "febrero marcado entero")
    choose_year(b, 2026)
    equal(b.eval(done), [], "la lista es del año elegido")

    # Otra pestaña quita las marcas.
    choose_year(b, 2027)
    b.eval("""localStorage.setItem('almanax-tracker:marks', '{}');
        dispatchEvent(new StorageEvent('storage', {key: 'almanax-tracker:marks'}))""")
    equal(b.eval(done), [], "cambio desde otra pestaña")

    # Un año que no ha llegado no se da por completado aunque haya marcas.
    seed(b, {"year:2027": "null", "marks": marks_for(january)})
    b.eval("window.fetch = () => new Promise((_, no) => { window.fail = () => no(new TypeError('x')); }); 0")
    open_month(b, 2027, 1)
    equal(b.eval(done), [], "año cargando")
    b.eval("fail()")
    b.wait("document.querySelector('#status .error')")
    equal(b.eval(done), [], "año con error")

    look = """(() => {
        const [a, c] = [1, 2].map(i => document.querySelector(`#month option:nth-child(${i})`));
        const style = (el, part) => getComputedStyle(el, part);
        const box = document.querySelector('#month').getBoundingClientRect(), list = a.getBoundingClientRect();
        return {tachado: [a, c].map(o => style(o.querySelector('.label')).textDecorationLine),
            color: style(a.querySelector('.label')).color === style(document.querySelector('#chars-hint')).color,
            marca: [a, c].map(o => style(o, '::before').content),
            alto: a.offsetHeight >= 44, dentro: list.left >= 0 && list.right <= innerWidth}; })()"""
    for scheme in ("light", "dark"):
        b.scheme(scheme)
        for width in (1280, 320):
            b.viewport(width, 844)
            seed(b, {"marks": marks_for(january + dates_between("2027-03-01", "2027-03-31"))})
            open_month(b, 2027, 2)
            b.click("#month")
            b.wait("document.querySelector('#month').matches(':open')")
            equal(b.eval(look), {"tachado": ["line-through", "none"], "color": True, "marca": ['"✓" / ""', '""'],
                                 "alto": True, "dentro": True}, f"lista de meses a {width} {scheme}")
            b.screenshot(SHOTS / f"lista-meses-{width}-{scheme}.png")
            b.key("ArrowDown")
            b.screenshot(SHOTS / f"lista-meses-foco-{width}-{scheme}.png")
            b.key("Enter")
            equal([text(b, "#month-title"), b.eval("document.activeElement.id")], ["Marzo 2027", "month"], "elegido con teclado")
            b.click("#month")
            b.wait("document.querySelector('#month').matches(':open')")
            b.screenshot(SHOTS / f"lista-meses-marzo-{width}-{scheme}.png")
            b.key("Escape")
            b.wait("!document.querySelector('#month').matches(':open')")
            equal([text(b, "#month-title"), b.eval("document.activeElement.id")], ["Marzo 2027", "month"], "Escape")
            b.click("#year")
            b.wait("document.querySelector('#year').matches(':open')")
            b.screenshot(SHOTS / f"lista-anos-{width}-{scheme}.png")
            b.key("Escape")


def open_month(b, year, month):
    b.eval(f"goTo({year}, {month - 1}); 0")


def adjacent(b):
    """Fechas de los meses vecinos que se ven."""
    return b.eval("[...document.querySelectorAll('.is-adjacent')].filter(d => d.offsetParent).map(d => d.dataset.date)")


def check_adjacent(b):
    """Los días de los meses vecinos completan las semanas, apagados pero igual de útiles."""
    b.block_api(True)
    b.viewport(1280, 1000)
    seed(b, {"chars": "2", "marks": mark("2026-12-29")})
    b.eval("window.today = () => '2027-01-13'; 0")
    open_month(b, 2027, 1)
    december = dates_between("2026-12-28", "2026-12-31")
    equal(adjacent(b), december, "vecinos de enero de 2027")
    equal(b.eval("document.querySelectorAll('#grid > *').length"), 35, "celdas de enero de 2027")
    day = sown()[december[0]]
    equal([text(b, cell(december[0], part)) for part in (".name", ".qty", ".buy")],
          [day["name"], f"×{day['qty'] * 2}", "Comprado"], "contenido de un día vecino")
    equal(text(b, cell(december[0], ".head")), "lun 28 de diciembre, mes anterior", "texto para lectores de pantalla")
    equal(b.eval(f"document.querySelector({json.dumps(cell(december[0], '.head'))}).innerText.includes('28')"), True, "número")
    equal(is_bought(b, december[1]), True, "marca previa en un día vecino")
    b.click(cell(december[0], ".bought"))
    equal(stored_marks(b), marks_for(december[:2]), "marca desde un día vecino")
    b.click(cell(december[0], ".name"))
    b.wait("document.querySelector('.copied')")
    equal(pasted(b), day["name"], "nombre copiado de un día vecino")
    for scheme in ("light", "dark"):
        b.scheme(scheme)
        color = "getComputedStyle(document.querySelector({})).color"
        equal(b.eval(color.format(json.dumps(cell(december[2], ".qty"))) + " !== "
                     + color.format(json.dumps(cell("2027-01-04", ".qty")))), True, f"vecino apagado en {scheme}")
        b.screenshot(SHOTS / f"vecinos-1280-{scheme}.png")
    b.viewport(390, 844)
    equal(adjacent(b), [], "sin vecinos en móvil")
    b.screenshot(SHOTS / "vecinos-390.png")
    b.viewport(899, 800)
    equal(adjacent(b), [], "sin vecinos en dos columnas")
    b.viewport(1280, 1000)

    open_month(b, 2026, 12)
    equal(adjacent(b), ["2026-11-30"] + dates_between("2027-01-01", "2027-01-03"), "vecinos de diciembre de 2026")
    equal(text(b, cell("2027-01-01", ".head")), "vie 1 de enero, mes siguiente", "mes siguiente")
    open_month(b, 2027, 2)
    equal(adjacent(b), [], "febrero de 2027 llena sus semanas")
    # Fuera de los años con datos, solo el número.
    for year, month, dates in ((2026, 1, dates_between("2025-12-29", "2025-12-31") + ["2026-02-01"]),
                               (2027, 12, ["2027-11-29", "2027-11-30", "2028-01-01", "2028-01-02"])):
        open_month(b, year, month)
        equal(adjacent(b), dates, f"vecinos de {month} de {year}")
        for date in dates:
            equal(b.eval(f"document.querySelector({json.dumps(cell(date))}).children.length"),
                  6 if date[:4] in ("2026", "2027") else 1, f"partes de {date}")

    # Hoy se marca y se busca en su mes, aunque también se vea como vecino.
    b.eval("window.today = () => '2026-12-30'; 0")
    b.click("#today")
    equal(b.eval("[...document.querySelectorAll('.is-today:not(.is-adjacent)')].map(d => d.dataset.date)"),
          ["2026-12-30"], "hoy en su mes")

    # El año vecino falla o tarda: el mes sigue entero y lo dice solo en esos días.
    seed(b, {"year:2026": "null"})
    b.eval("""state.years = {}; window.held = []; window.fetch = () => new Promise((_, no) => held.push(no)); 0""")
    open_month(b, 2027, 1)
    own = "document.querySelectorAll('.day:not(.is-adjacent) .name').length"
    equal([b.eval(own), text(b, "#status"), text(b, cell(december[0], ".no-data"))], [31, "", "Cargando…"], "vecino cargando")
    b.eval("held.forEach(no => no(new TypeError('x')))")
    b.wait(f"!document.querySelector({json.dumps(cell(december[0], '.no-data'))}).textContent.includes('Cargando')")
    equal([b.eval(own), text(b, "#status"), text(b, cell(december[0], ".no-data"))],
          [31, "", "No se ha podido cargar"], "vecino con error")
    b.screenshot(SHOTS / "vecinos-error.png")
    answer_api(b, [{"date": december[0], "tribute": {"quantity": 7, "item": NEW_ITEM}}])
    b.click("#update")
    b.wait(f"document.querySelector({json.dumps(cell(december[0], '.name'))})")
    equal(text(b, cell(december[0], ".name")), "Nuevo", "vecino recuperado al actualizar")


# Contraste entre el texto de un elemento y el fondo que se ve detrás, con los colores ya pintados.
PAINTED = """((selector, behind) => {
    const pen = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d');
    const el = document.querySelector(selector), back = [];
    for (let e = document.querySelector(behind); e; e = e.parentElement) back.unshift(getComputedStyle(e).backgroundColor);
    const light = colors => {
        colors.forEach(color => { pen.fillStyle = color; pen.fillRect(0, 0, 1, 1); });
        const [r, g, b] = [...pen.getImageData(0, 0, 1, 1).data].slice(0, 3).map(c => c / 255)
            .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const [lo, hi] = [light(back), light([...back, getComputedStyle(el).color])].sort((a, b) => a - b);
    return (hi + 0.05) / (lo + 0.05);
})"""


def readable(b, selector, where, behind=None):
    """`behind`: lo que tiene detrás, si no son sus propios ancestros."""
    ratio = b.eval(f"{PAINTED}({json.dumps(selector)}, {json.dumps(behind or selector)})")
    if ratio < 4.5:
        raise AssertionError(f"contraste de {selector} {where}: {ratio:.2f}")


def check_day_header(b):
    """El número del día encabeza la celda, grande y separado del objeto."""
    b.block_api(True)
    seed(b)
    b.eval("window.today = () => '2027-01-13'; 0")
    plain, today, neighbour = "2027-01-12", "2027-01-13", "2026-12-29"
    style = lambda date, part, prop: b.eval(
        f"getComputedStyle(document.querySelector({json.dumps(cell(date, part))})).{prop}")
    for scheme in ("light", "dark"):
        b.scheme(scheme)
        for width in (1280, 900, 700, 390):
            where = f"a {width} en {scheme}"
            b.viewport(width, 844)
            open_month(b, 2027, 1)
            for date in [plain, today] + [neighbour] * (width >= 900):
                equal(float(style(date, "time", "fontSize")[:-2]) >= 26, True, f"tamaño del día {where}")
                box = b.eval(f"""(() => {{
                    const day = document.querySelector({json.dumps(cell(date))});
                    const rect = part => day.querySelector(part).getBoundingClientRect();
                    const all = day.getBoundingClientRect(), head = rect('.head');
                    return [all.width - head.width, head.top - all.top].every(gap => gap >= 0 && gap <= 4)
                        && {['.name', '.qty', '.type'] + ['.icon'] * (width != 900)}.every(part => rect(part).top >= head.bottom); }})()""")
                equal(box, True, f"cabecera a lo ancho y encima del objeto, {date} {where}")
                readable(b, cell(date, "time"), where)
                readable(b, cell(date, ".buy"), where, cell(date, ".head") if width < 900 else None)
            equal([int(style(date, "time", "fontWeight")) >= 700 for date in (plain, today)], [True, True], "negrita")
            readable(b, cell(today, "strong"), where)
            if width == 900:
                equal(b.eval(f"""(part => part('strong').right < part('.icon').left)(part =>
                    document.querySelector({json.dumps(cell(today))}).querySelector(part).getBoundingClientRect())"""),
                      True, "el icono no tapa «Hoy»")
            equal(style(today, ".head", "backgroundColor") != style(plain, ".head", "backgroundColor"), True,
                  f"hoy distinto {where}")
            if width >= 900:
                equal(int(style(neighbour, "time", "fontWeight")) < 700, True, "vecino apagado")
            else:
                equal(b.eval(f"document.querySelector({json.dumps(cell(plain, '.head'))}).innerText.split(/\\s+/)"),
                      ["mar", "12"], f"día de la semana {where}")
                equal(float(style(plain, ".weekday", "fontSize")[:-2]) >= 16, True, "tamaño del día de la semana")
                readable(b, cell(today, ".weekday"), where)
            b.screenshot(SHOTS / f"dia-{width}-{scheme}.png")


def check_mark_month(b):
    """Un botón marca los días del mes que se ve; si ya lo están todos, los desmarca tras confirmar."""
    b.block_api(True)
    b.viewport(1280, 1000)
    january, neighbour = dates_between("2027-01-01", "2027-01-31"), "2026-12-29"
    button = "#mark-month"
    seed(b, {"marks": marks_for([neighbour, january[4]])})
    open_month(b, 2027, 1)
    equal(text(b, button), "Marcar todo el mes", "texto con el mes a medias")
    # Otra pestaña ha marcado un día y su aviso no ha llegado.
    other = marks_for([neighbour, january[4], "2027-03-01"])
    b.eval(f"localStorage.setItem('{PREFIX}marks', {json.dumps(json.dumps(other))})")
    b.click(button)
    everything = other | marks_for(january)
    equal(stored_marks(b), everything, "mes marcado, sin los vecinos")
    equal([is_bought(b, date) for date in (january[0], january[30], "2026-12-28")], [True, True, False], "celdas")
    equal(b.dialogs, [], "marcar no pregunta")
    equal(text(b, button), "Desmarcar todo el mes", "texto con el mes completo")
    b.screenshot(SHOTS / "mes-marcado.png")

    b.click(button)
    equal(b.dialogs[-1], "¿Desmarcar todo enero de 2027? También se quitarán las marcas que pusiste día a día.",
          "pregunta al desmarcar")
    equal(stored_marks(b), everything, "cancelar no cambia nada")
    b.answer_dialogs(True)
    b.eval(f"document.querySelector('{button}').focus()")
    b.key(" ")
    equal(stored_marks(b), marks_for([neighbour, "2027-03-01"]), "mes desmarcado con el teclado")
    equal(text(b, button), "Marcar todo el mes", "texto tras desmarcar")
    equal(b.eval("document.activeElement.id"), "mark-month", "foco en el botón")

    # Marcar el último día a mano también completa el mes, y quitar uno lo deja a medias.
    b.click(button)
    b.click(cell(january[9], ".bought"))
    equal(text(b, button), "Marcar todo el mes", "texto tras quitar un día")
    b.click(cell(january[9], ".bought"))
    equal(text(b, button), "Desmarcar todo el mes", "texto tras completar a mano")
    open_month(b, 2027, 2)
    equal(text(b, button), "Marcar todo el mes", "texto en otro mes")

    # La lista de compra cuenta enero como comprado.
    open_list(b, {"marks": marks_for(january)}, today="2027-01-01")
    equal(rows(b), {}, "lista con el mes comprado")

    # El texto cambia de largo, pero nada se mueve.
    where = "['#grid', '#prev', '#year'].map(s => (r => [r.x, r.y + scrollY])(document.querySelector(s).getBoundingClientRect()))"
    for width in (1280, 900, 768, 390, 320):
        b.viewport(width, 800)
        seed(b, {"marks": {}})
        open_month(b, 2027, 1)
        before = b.eval(where)
        b.click(button)
        equal(b.eval(where), before, f"página quieta al marcar el mes a {width}")
        equal(b.eval("document.documentElement.scrollWidth <= innerWidth"), True, f"sin desbordar a {width}")
        b.eval("scrollTo(0, 0)")
        b.screenshot(SHOTS / f"mes-marcado-{width}.png")

    # Solo cuentan los días con datos; sin ninguno, o mientras carga, no se puede pulsar.
    some = {date: day for date, day in synthetic_years()[2027].items() if date in january[:3]}
    seed(b, {"year:2027": some, "marks": {}})
    open_month(b, 2027, 1)
    b.click(button)
    equal([stored_marks(b), text(b, button)], [marks_for(january[:3]), "Desmarcar todo el mes"], "mes con datos a medias")
    off = f"document.querySelector('{button}').disabled"
    open_month(b, 2027, 2)
    equal([b.eval(off), text(b, button)], [True, "Marcar todo el mes"], "mes sin datos")
    b.eval("""state.years = {}; localStorage.removeItem('almanax-tracker:year:2027');
        window.fetch = () => new Promise((_, no) => { window.fail = () => no(new TypeError('x')); }); 0""")
    open_month(b, 2027, 1)
    equal([b.eval(off), text(b, button)], [True, "Marcar todo el mes"], "mes cargando")
    b.eval("fail()")
    b.wait("document.querySelector('#status .error')")
    equal(b.eval(off), True, "mes con error")



def check_new_years(b):
    """Un año posterior aparece en toda la aplicación en cuanto la API lo publica."""
    b.viewport(1280, 800)
    # La API de mentira lee sus respuestas de localStorage: por año, sus días, "falla", "sin red" o "cuelga".
    b.before_load("""window.asked = []; window.fetch = async url => {
        asked.push(url);
        const answers = JSON.parse(localStorage.getItem('api') || '{}');
        if (url.includes('/items/')) return new Response(JSON.stringify(
            {items: [{ankama_id: 1, name: 'Anillo'}, {ankama_id: 77, name: 'Nombre actual'}]}));
        const answer = answers[/from]=(\\d+)/.exec(url)[1]];
        if (answer === 'cuelga') return new Promise(() => {});
        if (answer === 'sin red') throw new TypeError('x');
        if (answer === 'falla') return new Response('{}', {status: 500});
        return answer ? new Response(JSON.stringify(answer)) : new Response('{}', {status: 404}); };""")

    def days(first, last, item=77):
        return [{"date": date, "tribute": {"quantity": 2, "item": {"ankama_id": item, "name": "Nombre viejo",
                 "subtype": "resources"}}} for date in dates_between(first, last)]

    def reopen(answers, extra):
        b.open(URL + "?test")
        b.eval(f"localStorage.clear(); localStorage.setItem('api', {json.dumps(json.dumps(answers))})")
        seed(b, extra)

    def probed():
        return b.eval("asked.filter(url => url.includes('almanax?')).map(url => /from]=(\\d+)/.exec(url)[1])")

    settled = "yearsLoad === null"
    options = "[...document.querySelectorAll('#year option')].map(o => o.textContent)"
    checked = "localStorage.getItem('almanax-tracker:years-checked')"
    today = datetime.date.today().isoformat()
    yesterday = {"years-checked": "2026-01-01"}

    # Sin publicar: se pregunta una vez al día, no en cada visita ni en cada clic.
    reopen({}, yesterday)
    b.wait(settled)
    equal([probed(), b.eval(options), b.eval(checked)], [["2028"], ["2026", "2027"], today], "2028 sin publicar")
    b.open(URL)
    b.click("#next")
    b.eval("document.dispatchEvent(new Event('visibilitychange'))")
    equal(probed(), [], "sin repetir la pregunta el mismo día")

    # Si falla no molesta, y se vuelve a intentar en la próxima visita.
    for answer in ("falla", "sin red", "cuelga"):
        reopen({"2028": answer}, yesterday)
        if answer != "cuelga":
            b.wait(settled)
        b.click("#next")
        b.eval("document.dispatchEvent(new Event('visibilitychange'))")
        equal([probed(), b.eval(options), b.eval(checked)], [["2028"], ["2026", "2027"], "2026-01-01"], answer)
        equal([text(b, "#status"), b.eval("document.querySelector('#alerts').innerText.trim()"), b.eval("document.querySelectorAll('.day .name').length > 27")],
              ["", "", True], f"la aplicación sigue igual: {answer}")
        b.click("#update")
        b.wait("document.querySelector('#update-status').textContent === 'Datos actualizados.' || "
               "document.querySelector('#update-status .error')")

    # Publicado a medias, y 2029 todavía no.
    reopen({"2028": days("2028-01-01", "2028-03-15")}, yesterday)
    title = text(b, "#month-title")
    b.wait(settled)
    equal([probed(), b.eval(options)], [["2028", "2029"], ["2026", "2027", "2028"]], "2028 publicado")
    equal(text(b, "#month-title"), title, "la vista no se mueve")
    choose_year(b, 2027)
    choose_month(b, 12)
    b.wait(f"document.querySelector({json.dumps(cell('2028-01-01', '.name'))})?.textContent === 'Nombre actual'")
    b.click("#next")
    equal([text(b, "#month-title"), disabled(b)], ["Enero 2028", [False, False]], "enero de 2028")
    b.click("#mark-month")
    january = dates_between("2028-01-01", "2028-01-31")
    equal(stored_marks(b), {date: {"id": 77, "qty": 2} for date in january}, "enero de 2028 marcado")
    choose_month(b, 3)
    equal(text(b, cell("2028-03-16", ".no-data")), "Sin datos todavía", "día sin publicar")
    choose_month(b, 12)
    equal(disabled(b), [False, True], "2028 es el último año")

    # Guardado: sigue ahí sin red y sin volver a preguntar.
    b.eval("""localStorage.setItem('api', JSON.stringify({2028: 'sin red', 2029: 'sin red'}))""")
    b.open(URL)
    equal([b.eval(options), probed()], [["2026", "2027", "2028"], []], "2028 sin red")
    b.eval("window.today = () => '2027-12-28'; 0")
    b.click("#tab-list")
    equal(date_range(b), ["2027-12-28", "2028-01-03"], "7 días que cruzan a 2028")
    equal(b.eval("['from', 'to'].flatMap(id => [$(id).min, $(id).max])"), ["2026-01-01", "2028-12-31"] * 2, "límites")
    set_date(b, "to", "2028-02-02")
    equal(text(b, "[data-id='77'] .qty"), "×4", "febrero pendiente y enero comprado")
    set_date(b, "to", "2029-01-01")
    equal(text(b, "#list-status"), "Elige fechas entre el 1 de enero de 2026 y el 31 de diciembre de 2028.", "aviso")

    # «Actualizar datos» pregunta aunque ya se haya hecho hoy, y encuentra varios años.
    reopen({"2028": days("2028-01-01", "2028-12-31"), "2029": days("2029-01-01", "2029-12-31")}, {})
    equal([probed(), b.eval(options)], [[], ["2026", "2027"]], "ya preguntado hoy")
    b.click("#update")
    b.wait(f"{options}.length === 4 && {settled}")
    equal(b.eval(options), ["2026", "2027", "2028", "2029"], "2028 y 2029")

    # Abierta por primera vez en 2028: al encontrar el año, va a hoy.
    for view in ("cal", "list"):
        reopen({"2028": days("2028-01-01", "2028-12-31")}, {})
        b.eval("window.today = () => '2028-02-10'; showToday(); 0")
        equal(text(b, "#month-title"), "Diciembre 2027", "hoy aún sin publicar")
        b.click(f"#tab-{view}")
        b.eval("checkYears()")
        b.wait(settled)
        if view == "list":
            equal([date_range(b), text(b, "[data-id='77'] .qty")], [["2028-02-10", "2028-02-16"], "×14"], "lista de hoy")
            b.click("#tab-cal")
        equal([text(b, "#month-title"), b.eval("document.querySelector('.is-today')?.dataset.date")],
              ["Febrero 2028", "2028-02-10"], "va a hoy")


def check_states(b):
    message = "document.querySelector('#status').textContent"
    b.viewport(1280, 800)
    b.block_api(True)
    b.open(URL)
    b.wait(f"{message}.includes('No se han podido cargar los datos de')")
    year = b.eval("document.querySelector('#year').value")
    equal(text(b, "#status p"), f"No se han podido cargar los datos de {year}. {OFFLINE}", "texto de error")
    equal(text(b, "#status button"), "Reintentar", "botón de error")
    equal(b.eval("document.querySelectorAll('.day').length"), 0, "días con error")
    b.screenshot(SHOTS / "error.png")

    b.eval("window.fetch = async () => new Response('{}', {status: 500}); 0")
    b.click("#status button")
    b.wait(f"{message}.includes('dofusdu.de')")
    equal(text(b, "#status p"), f"No se han podido cargar los datos de {year}. El fallo es de dofusdu.de, "
          "no de tu conexión. Prueba más tarde.", "texto con un error 500")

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
    equal(b.eval("document.querySelectorAll('.day:not(.is-adjacent) .name').length"), 30, "días con datos sin conexión")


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
    b.eval("document.querySelector('#chars').dispatchEvent(new Event('change', {bubbles: true}))")
    for value in ("0", "", "2.5", "1000"):
        type_chars(b, value)
        equal(text(b, qty), "×6", f"cantidad tras escribir {value!r}")
    b.eval("document.querySelector('#chars').dispatchEvent(new Event('change', {bubbles: true}))")
    equal(b.eval("document.querySelector('#chars').value"), "3", "el campo vuelve al último válido")
    b.open(URL)
    equal(b.eval("document.querySelector('#chars').value"), "3", "personajes tras recargar")
    equal(text(b, qty), "×6", "cantidad tras recargar")
    equal(is_bought(b, marked), True, "la marca sigue")

    # Al teclear, los valores intermedios (100, 2) son válidos, pero el resultado no.
    seed(b, {"chars": "8"})
    for typed, final in (("1000", "8"), ("2.5", "8"), ("12", "12"), ("1000", "12")):
        b.eval("document.querySelector('#chars').select()")
        b.type(typed)
        b.key("Tab")
        equal(b.eval("document.querySelector('#chars').value"), final, f"campo tras teclear {typed}")
        equal(b.eval(f"localStorage.getItem('{PREFIX}chars')"), final, f"guardado tras teclear {typed}")
        equal(text(b, qty), f"×{2 * int(final)}", f"cantidad tras teclear {typed}")

    # Salir del campo con un clic no debe repintar la casilla que se está pulsando.
    b.eval("document.querySelector('#chars').select()")
    b.type("3")
    b.click(cell(seeded_day(2), ".bought"))
    equal(is_bought(b, seeded_day(2)), True, "clic en una casilla justo después de teclear")


def check_per_character(b):
    """Con varios personajes, junto a la cantidad multiplicada va la de uno solo."""
    b.block_api(True)
    b.viewport(1280, 800)
    day = seeded_day(2)
    per = cell(day, ".per")
    shown = "[...document.querySelectorAll('.per')].length"
    seed(b, {"chars": "1", "marks": {}})
    open_month(b, int(day[:4]), int(day[5:7]))
    equal(b.eval(shown), 0, "sin cantidad original con un personaje")
    type_chars(b, "3")
    equal(text(b, cell(day, ".qty")), "×6", "cantidad multiplicada")
    equal(text(b, f"{per} [aria-hidden]"), "2 c/u", "texto visible")
    equal(text(b, f"{per} .sr-only"), "por personaje: 2", "nombre accesible")

    open_list(b, {"chars": "3"})
    week = dates_between(LIST_TODAY, "2027-01-01")
    base = {}
    for date in week:
        item = sown()[date]["id"]
        base[item] = base.get(item, 0) + item
    equal({int(k): v for k, v in b.eval("""Object.fromEntries([...document.querySelectorAll('.row')]
              .map(r => [r.dataset.id, r.querySelector('.per .sr-only').textContent]))""").items()},
          {item: f"por personaje: {total}" for item, total in base.items()}, "originales de la lista")
    type_chars(b, "1")
    equal(b.eval("document.querySelectorAll('.row .per').length"), 0, "se retira de la lista")
    b.click("#tab-cal")
    equal(b.eval(shown), 0, "se retira del calendario")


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

    # Diciembre y enero abren dos años, así que puede haber dos peticiones retenidas.
    # Respuesta retenida que solo cambia el día marcado: lo que se marque mientras tanto se conserva.
    day = {"date": marked, "tribute": {"quantity": 7, "item": {
        "ankama_id": 99, "name": "Nuevo", "subtype": "resources", "image_urls": {"icon": ICON}}}}
    b.eval(f"""window.realFetch = fetch; window.held = []; window.answer = () => held.forEach(send => send());
        window.fetch = async url => url.includes('/items/') ? new Response({json.dumps(json.dumps({"items": [NEW_ITEM]}))})
            : new Promise(done => {{ held.push(() => done(new Response({json.dumps(json.dumps([day]))}))); }}); 0""")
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


def check_names(b):
    """El almanax trae nombres anticuados: el bueno se toma por id de las listas de objetos."""
    b.block_api(True)
    b.viewport(1280, 800)
    stale, other = "2027-03-10", "2027-03-11"
    name = lambda date: text(b, cell(date, ".name"))
    years = {year: {date: day | ({"id": 33318, "name": "Viejo", "subtype": "resources"} if date == stale else {})
                    for date, day in days.items()} for year, days in synthetic_years().items()}
    marks = {stale: {"id": 33318, "qty": years[2027][stale]["qty"]}} | mark(other)
    current = [{"ankama_id": 33318, "name": "Extracto nuevo", "image_urls": {"icon": ICON.replace("gray", "navy")}}]
    old_cache = {f"year:{year}": days for year, days in years.items()} | {"names-2": "", "marks": marks}
    warning = "#names-status"

    # Datos guardados antes de este cambio y sin red: el calendario funciona y lo dice.
    seed(b, old_cache)
    open_month(b, 2027, 3)
    b.wait(f"document.querySelector('{warning} .error')")
    equal([name(stale), is_bought(b, stale)], ["Viejo", True], "sin lista de objetos")
    equal(text(b, f"{warning} p"), "No se han podido comprobar los nombres de los objetos: alguno puede estar "
          "anticuado.", "aviso de nombres")
    b.screenshot(SHOTS / "nombres-error.png")

    # Reintentar corrige lo guardado sin tocar las marcas ni volver a pedir el almanax.
    answer_api(b, None, current)
    b.click(f"{warning} button")
    b.wait(f"document.querySelector({json.dumps(cell(stale, '.name'))}).textContent === 'Extracto nuevo'")
    equal([stored_marks(b), is_bought(b, stale)], [marks, True], "marcas tras corregir")
    equal(b.eval(f"document.querySelector({json.dumps(cell(stale, 'img'))}).getAttribute('src')"),
          current[0]["image_urls"]["icon"], "icono nuevo")
    equal(name(other), sown()[other]["name"], "un objeto que no está en la lista conserva su nombre")
    equal([text(b, warning), b.eval("document.activeElement.id")], ["", "update"], "aviso retirado")
    equal(b.eval("asked.some(url => url.includes('almanax'))"), False, "sin pedir el almanax")
    b.click(cell(stale, ".name"))
    b.wait("document.querySelector('.copied')")
    equal(pasted(b), "Extracto nuevo", "nombre copiado")

    # Una sola vez: en la siguiente visita sale corregido sin red y sin avisos.
    b.open(URL)
    b.eval("window.asked = 0; window.fetch = async () => { asked++; throw new TypeError('x'); }; 0")
    open_month(b, 2027, 3)
    equal([name(stale), b.eval("asked"), text(b, warning)], ["Extracto nuevo", 0, ""], "siguiente visita sin red")
    open_list(b, {key: old_cache[key] for key in ("year:2026", "year:2027")} | {
        "names-2": {33318: {"name": "Extracto nuevo", "subtype": "breeding"}, 1: None, 2: None, 3: None, 5: None}}, today=stale)
    equal(text(b, row(33318, ".name")), "Extracto nuevo", "nombre en la lista")

    # Al abrir con red, lo guardado se corrige solo.
    b.open(URL + "?test")
    b.eval(f"localStorage.removeItem('{PREFIX}names-2')")
    b.open(URL)
    b.wait(f"document.querySelector('{warning} .error')")
    answer_api(b, None, current)
    b.eval("loadNames(); 0")
    b.wait("document.querySelector('#names-status').textContent === ''")
    equal(b.eval(f"JSON.parse(localStorage.getItem('{PREFIX}names-2'))[33318].name"), "Extracto nuevo", "guardado")

    # Actualizar vuelve a comprobar todos; si las listas fallan, vale el último nombre conocido.
    seed(b, old_cache | {"names-2": {33318: {"name": "Intermedio", "subtype": "resources"}, 1: None, 2: None, 3: None, 5: None}})
    open_month(b, 2027, 3)
    equal(name(stale), "Intermedio", "nombre conocido")
    done = "!document.querySelector('#update').disabled"
    day = [{"date": stale, "tribute": {"quantity": marks[stale]["qty"], "item": {
        "ankama_id": 33318, "name": "Viejo", "subtype": "resources"}}}]
    answer_api(b, day, None)
    b.click("#update")
    b.wait(done)
    equal([text(b, "#update-status"), name(stale)], ["Datos actualizados.", "Intermedio"], "almanax sin listas")
    equal(b.eval(f"document.querySelector('{warning} .error').offsetHeight > 0"), True, "aviso al actualizar")
    answer_api(b, day, current)
    b.click("#update")
    b.wait(done)
    equal([name(stale), text(b, warning)], ["Extracto nuevo", ""], "nombre actualizado")
    equal(stored_marks(b), marks, "marcas tras actualizar")

    # Sin sitio para los nombres no se habla de perder marcas, y las marcas entran.
    seed(b, old_cache)
    b.wait(f"document.querySelector('{warning} .error')")
    b.eval(f"""const save = Storage.prototype.setItem; Storage.prototype.setItem = function (key, value) {{
        if (key === '{PREFIX}names-2') throw new Error('lleno'); save.call(this, key, value); }}; 0""")
    answer_api(b, None, current)
    open_month(b, 2027, 3)
    b.click(f"{warning} button")
    b.wait(f"document.querySelector({json.dumps(cell(stale, '.name'))}).textContent === 'Extracto nuevo'")
    b.click(cell("2027-03-12", ".bought"))
    equal(stored_marks(b), marks | mark("2027-03-12"), "marcas sin sitio para nombres")
    equal(b.eval("document.querySelector('#storage-warning').hidden"), True, "sin alarma de guardado")

    # Con la API real desde file://, primero lo guardado y después una visita nueva.
    real = "Extracto pequeño de resistencia"
    b.block_api(False)
    seed(b, old_cache)
    open_month(b, 2027, 3)
    b.wait(f"document.querySelector({json.dumps(cell(stale, '.name'))}).textContent === '{real}'")
    equal(stored_marks(b), marks, "marcas con la API real")
    b.open(URL + "?test")
    b.eval("localStorage.clear()")
    b.open(URL)
    open_month(b, 2027, 3)
    b.wait(f"document.querySelector({json.dumps(cell(stale, '.name'))})?.textContent === '{real}'")
    equal(name("2027-03-17"), "Capa de pío verde", "equipable con la API real")
    b.screenshot(SHOTS / "nombres-reales.png")


def check_categories(b):
    """Ganadería y runas se separan de los recursos por el tipo que dan las listas de objetos."""
    b.block_api(True)
    days = dates_between("2027-01-04", "2027-01-09")
    ids = [1, 2, 3, 4, 60, 70]
    subtypes = ["equipment", "consumables", "resources", "quest", "resources", "resources"]
    labels = ["Equipable", "Consumible", "Recurso", "Otro", "Ganadería", "Runa"]
    year = {date: {"date": date, "id": item, "name": f"Objeto {item}", "subtype": subtype, "icon": ICON, "qty": 1}
            for date, item, subtype in zip(days, ids, subtypes)}
    items = [{"ankama_id": 60, "name": "Extracto", "type": {"id": 257}},
             {"ankama_id": 70, "name": "Runa Vi", "type": {"id": 133}}]
    shown = lambda: [text(b, cell(date, ".type")) for date in days]
    january = lambda: open_month(b, 2027, 1)

    b.viewport(1280, 900)
    seed(b, {"year:2026": {}, "year:2027": year, "names-2": "", "marks": {}})
    january()
    b.wait("document.querySelector('#names-status .error')")
    equal(shown(), labels[:4] + ["Recurso", "Recurso"], "sin listas queda la categoría del almanax")
    answer_api(b, None, items)
    b.click("#names-status button")
    b.wait(f"document.querySelector({json.dumps(cell(days[4], '.type'))}).textContent === 'Ganadería'")
    equal(shown(), labels, "categorías")

    b.open(URL)
    b.eval("window.today = () => '2027-01-04'; 0")
    january()
    equal(shown(), labels, "categorías en otra visita sin red")
    for view in ("cal", "list"):
        b.click(f"#tab-{view}")
        place = [cell(date, ".type") if view == "cal" else row(item, ".type") for date, item in zip(days, ids)]
        equal([text(b, each) for each in place], labels, f"categorías en {view}")
        for scheme in ("light", "dark"):
            b.scheme(scheme)
            for width in (1280, 390):
                b.viewport(width, 900)
                for each in place:
                    readable(b, each, f"a {width} en {scheme}")
                b.screenshot(SHOTS / f"categorias-{view}-{width}-{scheme}.png")
            colors = [b.eval(f"getComputedStyle(document.querySelector({json.dumps(each)})).backgroundColor")
                      for each in place]
            equal(len(set(colors)), 6, f"un color por categoría en {scheme}")
    b.viewport(1280, 900)
    january()

    # Categorías guardadas antes de separar los grabados: se vuelven a pedir solas.
    marks = {days[4]: {"id": 60, "qty": 1}}
    old = {"60": {"name": "Grabado", "subtype": "resources"}}
    seed(b, {"year:2026": {}, "year:2027": year, "names": old, "marks": marks})
    january()
    b.wait("document.querySelector('#names-status .error')")
    answer_api(b, None, [{"ankama_id": 60, "name": "Grabado", "type": {"id": 149}}])
    b.click("#names-status button")
    b.wait(f"document.querySelector({json.dumps(cell(days[4], '.type'))}).textContent === 'Runa'")
    equal([stored_marks(b), is_bought(b, days[4])], [marks, True], "marcas tras recategorizar")
    equal(b.eval(f"localStorage.getItem('{PREFIX}names')"), None, "caché antigua retirada")

    # Con la API real: un extracto, una runa y un grabado.
    b.block_api(False)
    b.open(URL + "?test")
    b.eval("localStorage.clear()")
    b.open(URL)
    open_month(b, 2027, 3)
    label = lambda date: f"document.querySelector({json.dumps(cell(date, '.type'))})?.textContent"
    b.wait(f"{label('2027-03-10')} === 'Ganadería' && {label('2027-03-18')} === 'Runa' && {label('2027-03-23')} === 'Runa'")
    equal(b.eval(label("2027-03-17")), "Equipable", "la capa sigue siendo equipable")
    b.screenshot(SHOTS / "categorias-reales.png")


def check_storage_warning(b):
    b.block_api(True)
    b.viewport(1280, 800)
    seed(b)
    equal(b.eval("document.querySelector('#storage-warning').hidden"), True, "sin aviso si todo va bien")
    seed(b, {"marks": "{roto"})
    equal(b.eval("document.querySelector('#storage-warning').offsetHeight > 0"), True, "aviso visible")
    equal(text(b, "#storage-warning p"), "No se han podido leer las marcas que tenías guardadas. Descarga la "
          "copia por si se puede reparar, o importa un archivo de marcas que exportaras antes.",
          "texto de marcas rotas")
    b.screenshot(SHOTS / "marcas-rotas.png")

    # La copia se puede recuperar también en otra visita, hasta que se descarta.
    b.click(cell(seeded_day(3), ".bought"))
    b.open(URL)
    equal(is_bought(b, seeded_day(3)), True, "marca nueva tras recargar")
    folder = SHOTS / "copia"
    folder.mkdir()
    b.downloads_to(folder)
    b.eval("window.today = () => '2027-03-04'; 0")
    equal([text(b, "#backup-download"), text(b, "#backup-drop")], ["Descargar copia", "Descartar copia"], "botones")
    b.click("#backup-download")
    saved = folder / "almanax-marcas-ilegibles-2027-03-04.txt"
    wait_until(saved.exists, "no se descargó la copia")
    equal(saved.read_text(encoding="utf-8"), "{roto", "contenido de la copia")
    b.click("#backup-drop")
    equal(b.dialogs[-1], "¿Borrar la copia de las marcas ilegibles? Si no la has descargado, no podrás "
          "recuperarla.", "confirmación de descarte")
    equal(b.eval(f"localStorage.getItem('{PREFIX}marks-backup')"), "{roto", "cancelar conserva la copia")
    b.answer_dialogs(True)
    b.click("#backup-drop")
    equal(b.eval(f"localStorage.getItem('{PREFIX}marks-backup')"), None, "copia descartada")
    equal(b.eval("document.querySelector('#storage-warning').hidden"), True, "sin aviso tras descartar")
    equal(b.eval("document.activeElement.id"), "update", "foco tras descartar")
    equal(stored_marks(b), mark(seeded_day(3)), "las marcas nuevas siguen")

    # Si la copia no cabe, el original no se toca aunque otras escrituras sí quepan.
    b.eval(f"""localStorage.setItem('{PREFIX}marks', '{{roto'); localStorage.removeItem('{PREFIX}marks-backup');
        const save = Storage.prototype.setItem; Storage.prototype.setItem = function (key, value) {{
            if (key === '{PREFIX}marks-backup') throw new Error('lleno'); save.call(this, key, value); }};
        dispatchEvent(new StorageEvent('storage', {{key: '{PREFIX}marks'}}))""")
    b.click(cell(seeded_day(2), ".bought"))
    equal(is_bought(b, seeded_day(2)), True, "marca en memoria sin copia")
    equal(b.eval(f"localStorage.getItem('{PREFIX}marks')"), "{roto", "original conservado sin copia")
    equal(text(b, "#storage-warning p"), "No se han podido leer las marcas que tenías guardadas, y las nuevas no "
          "se están guardando porque no caben junto a la copia de las antiguas. Descarga la copia y después "
          "descártala.", "aviso de que no se guarda")
    b.screenshot(SHOTS / "copia-sin-sitio.png")
    b.click("#backup-drop")
    equal(stored_marks(b), mark(seeded_day(2)), "al descartar se guardan las nuevas")
    equal(b.eval("document.querySelector('#storage-warning').hidden"), True, "sin aviso al volver a guardar")

    seed(b, {"marks": {}})
    date = seeded_day(2)
    b.eval("Storage.prototype.setItem = () => { throw new Error('lleno'); }; 0")
    b.click(cell(date, ".bought"))
    equal(is_bought(b, date), True, "la marca vale mientras la página siga abierta")
    equal(text(b, "#storage-warning p"), "El navegador no permite guardar. Las marcas se perderán al cerrar "
          "la página.", "texto sin almacenamiento")


def check_no_shift(b):
    """Ningún mensaje que llega tarde mueve el calendario ni tapa el final de la página."""
    b.block_api(True)
    marked = seeded_day(2)
    top = "document.querySelector('#grid').getBoundingClientRect().top + scrollY"
    for width in (1280, 768, 375):
        b.viewport(width, 800)
        seed(b, {"marks": mark(marked)})
        before = b.eval(top)
        b.eval("window.held = []; window.fail = () => held.forEach(no => no(new TypeError('x')));"
               " window.fetch = () => new Promise((_, no) => held.push(no)); 0")
        b.click("#update")
        equal(text(b, "#update-status"), "Actualizando…", "actualizando")
        equal(b.eval(top), before, f"calendario quieto al actualizar a {width}")
        b.eval("fail()")
        b.wait("document.querySelector('#update-status .error')")
        equal(b.eval(top), before, f"calendario quieto con el error a {width}")
        b.screenshot(SHOTS / f"aviso-error-{width}.png")
        answer_api(b, [{"date": marked, "tribute": {"quantity": 7, "item": NEW_ITEM}}])
        b.click("#update-status button")
        b.wait("!document.querySelector('#notice').hidden")
        equal(b.eval(top), before, f"calendario quieto con el aviso a {width}")
        b.eval("scrollTo(0, 0)")
        b.screenshot(SHOTS / f"aviso-marca-{width}.png")
        equal(b.eval("(r => r.top >= 0 && r.bottom <= innerHeight)"
                     "(document.querySelector('#notice').getBoundingClientRect())"), True, f"aviso a la vista a {width}")
        b.eval("scrollTo(0, document.documentElement.scrollHeight)")
        equal(b.eval("document.querySelector('#grid').getBoundingClientRect().bottom <="
                     " document.querySelector('#alerts').getBoundingClientRect().top"), True,
              f"el aviso no tapa el final a {width}")
        # El mensaje de éxito se retira solo, sin mover nada aunque se esté al final de la página.
        scroll = b.eval("scrollY")
        b.wait("getComputedStyle(document.querySelector('#update-status')).visibility === 'hidden'")
        equal(b.eval("scrollY"), scroll, f"página quieta al irse el mensaje a {width}")
        b.click("#notice button")
        # Un fallo de guardado que aparece a mitad de uso tampoco empuja las casillas.
        b.eval("Storage.prototype.setItem = () => { throw new Error('lleno'); }; 0")
        b.click(cell(marked, ".bought"))
        equal(b.eval("document.querySelector('#storage-warning').hidden"), False, "aviso de guardado")
        equal(b.eval(top), before, f"calendario quieto con el aviso de guardado a {width}")


def check_open_today(b):
    """Al abrir, hoy se ve entero en cualquier tamaño, con datos guardados o recién descargados."""
    b.block_api(True)
    if not datetime.date(2026, 1, 1) <= datetime.date.today() <= datetime.date(2027, 12, 31):
        return
    visible = """(r => r.top >= 0 && r.bottom <= innerHeight)(document.querySelector('.is-today')
        .getBoundingClientRect())"""
    for size in ((1920, 1080), (1366, 650), (1280, 800), (899, 800), (700, 800), (390, 844), (320, 568)):
        b.viewport(*size)
        seed(b)
        equal(b.eval(visible), True, f"hoy a la vista al abrir a {size}")
        b.open(URL)
        equal(b.eval(visible), True, f"hoy a la vista al recargar a {size}")
    b.screenshot(SHOTS / "hoy-320.png")
    year = datetime.date.today().year
    answer = json.dumps(json.dumps([{"date": date, "tribute": {"quantity": day["qty"], "item": {
        "ankama_id": day["id"], "name": day["name"], "subtype": day["subtype"]}}}
        for date, day in synthetic_years()[year].items()]))
    b.eval(f"""localStorage.clear(); state.years = {{}}; window.fetch = url => new Promise(done => {{
        if (url.includes('={year}-')) window.answer = () => done(new Response({answer})); }}); showToday(); 0""")
    equal(b.eval("document.querySelectorAll('.day').length"), 0, "sin días mientras carga")
    b.eval("answer()")
    b.wait("document.querySelector('.is-today')")
    b.wait(visible, timeout=3)


def check_affordances(b):
    b.block_api(True)
    b.viewport(1280, 800)
    seed(b)
    equal(b.eval("document.title"), b.eval("document.querySelector('h1').textContent"), "un solo nombre")
    b.click("#tab-list")
    equal(b.eval("""['from', 'to'].flatMap(id => [undefined, '::-webkit-calendar-picker-indicator'].map(part =>
        getComputedStyle(document.getElementById(id), part).cursor))"""), ["pointer"] * 4, "puntero en las fechas")
    for scheme in ("light", "dark"):
        b.scheme(scheme)
        for selector in ("#tab-list", "[data-preset='7']", "#tab-cal"):
            color = f"getComputedStyle(document.querySelector({json.dumps(selector)})).backgroundColor"
            resting = b.eval(color)
            b.press(selector)
            pressed = b.eval(color)
            b.release()
            if pressed == resting:
                raise AssertionError(f"{selector} no cambia al pulsarlo en {scheme}")
            b.click("#tab-list")


LIST_TODAY = "2026-12-26"  # 7 y 30 días cruzan de año


def sown():
    """Todos los días sembrados, de los dos años."""
    return {date: day for days in synthetic_years().values() for date, day in days.items()}


def dates_between(start, end):
    first, last = map(datetime.date.fromisoformat, (start, end))
    return [(first + datetime.timedelta(n)).isoformat() for n in range((last - first).days + 1)]


def mark(date):
    day = sown()[date]
    return {date: {"id": day["id"], "qty": day["qty"]}}


def marks_for(dates):
    return {date: value for each in dates for date, value in mark(each).items()}


def open_list(b, extra={}, today=LIST_TODAY):
    seed(b, {"chars": "1", "marks": {}} | extra)
    b.eval(f"window.today = () => '{today}'; 0")
    b.click("#tab-list")


def set_date(b, field, value):
    b.eval(f"""(() => {{ const i = document.querySelector('#{field}'); i.value = '{value}';
        i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()""")


def date_range(b):
    return b.eval("[document.querySelector('#from').value, document.querySelector('#to').value]")


def rows(b):
    """Lo que se ve en cada fila: {id: [total, días, hecha]}."""
    return {int(key): value for key, value in b.eval("""Object.fromEntries(
        [...document.querySelectorAll('.row')].map(r => [r.dataset.id, [
            r.querySelector('.qty').textContent, r.querySelector('.days').textContent,
            r.querySelector('.bought').checked]]))""").items()}


def expected_rows(start, end, chars, bought=()):
    dates = {}
    for date in dates_between(start, end):
        if date not in bought:
            dates.setdefault(sown()[date]["id"], []).append(date)
    # En los datos sembrados la cantidad por personaje es igual al id.
    return {item: [f"×{item * len(each) * chars}", "1 día" if len(each) == 1 else f"{len(each)} días", False]
            for item, each in dates.items()}


def row(item, part=""):
    return f".row[data-id='{item}'] {part}".strip()


def check_list(b):
    b.block_api(True)
    b.viewport(1280, 800)
    open_list(b, {"chars": "3"})
    equal(b.eval("['cal', 'list'].map(v => [document.querySelector('#view-' + v).offsetHeight > 0,"
                 " document.querySelector('#tab-' + v).ariaPressed])"),
          [[False, "false"], [True, "true"]], "vista visible y pestaña pulsada")
    week = [LIST_TODAY, "2027-01-01"]
    equal(date_range(b), week, "rango al abrir")
    equal(rows(b), expected_rows(*week, 3), "filas de 7 días")
    first = b.eval("document.querySelector('.row').dataset.id")
    equal(int(first), sown()[LIST_TODAY]["id"], "primero lo que antes hace falta")
    equal([text(b, row(2, part)) for part in (".name", ".type", "label")],
          ["Poción", "Consumible", "Comprado"], "contenido de una fila")
    for preset, label, end in (("30", "30 días", "2027-01-24"), ("year", "Fin de año", "2026-12-31"),
                               ("7", "7 días", "2027-01-01")):
        button = f"[data-preset='{preset}']"
        equal(text(b, button), label, "texto del atajo")
        b.click(button)
        equal(date_range(b), [LIST_TODAY, end], f"rango de {label}")
        equal(rows(b), expected_rows(LIST_TODAY, end, 3), f"filas de {label}")
        equal(b.eval("[...document.querySelectorAll('[data-preset][aria-pressed=true]')]"
                     ".map(p => p.dataset.preset)"), [preset], "atajo activo")
    b.screenshot(SHOTS / "lista.png")

    # Dos semanas: el objeto 2 sale tres veces y el usuario ya tenía comprado uno de esos días.
    span = ["2026-12-20", "2027-01-02"]
    potions = [date for date in dates_between(*span) if sown()[date]["id"] == 2]
    equal(len(potions), 3, "días sembrados con el objeto 2")
    before = marks_for([potions[0], "2026-03-01"])
    open_list(b, {"marks": before})
    set_date(b, "from", span[0])
    set_date(b, "to", span[1])
    equal(rows(b), expected_rows(*span, 1, potions[:1]), "excluye lo ya comprado")
    b.eval(f"document.querySelector({json.dumps(row(2, '.bought'))}).focus()")
    b.key(" ")
    equal(rows(b)[2], ["×4", "2 días", True], "fila hecha y a la vista")
    equal(b.eval(f"document.activeElement === document.querySelector({json.dumps(row(2, '.bought'))})"),
          True, "el foco sigue en la casilla de la fila")
    equal(b.eval(f"getComputedStyle(document.querySelector({json.dumps(row(2, '.name'))}))"
                 ".textDecorationLine.includes('line-through')"), True, "fila hecha tachada")
    equal(stored_marks(b), before | marks_for(potions), "marcas de la fila")
    b.screenshot(SHOTS / "lista-hecha.png")
    b.click("#tab-cal")
    b.click("#today")
    december = [date for date in potions if date < "2027"]
    equal([is_bought(b, date) for date in december], [True] * len(december), "días marcados en el calendario")

    # Quitar un día en el calendario y volver a marcar la fila: deshacer sigue abarcando los dos.
    b.click(cell(potions[1], ".bought"))
    b.click("#tab-list")
    equal(date_range(b), span, "las fechas puestas a mano se conservan")
    equal(rows(b)[2], ["×2", "1 día", False], "fila pendiente en parte")
    b.click(row(2, ".bought"))
    equal(rows(b)[2], ["×4", "2 días", True], "fila hecha otra vez")
    b.click(row(2, ".bought"))
    equal(stored_marks(b), before, "desmarcar devuelve las marcas anteriores")
    equal(rows(b)[2], ["×4", "2 días", False], "fila pendiente otra vez")

    # Un día marcado a mano después de deshacer no pertenece a la fila.
    b.click("#tab-cal")
    b.click(cell(potions[1], ".bought"))
    b.click("#tab-list")
    b.click(row(2, ".bought"))
    b.click(row(2, ".bought"))
    equal(stored_marks(b), before | mark(potions[1]), "deshacer respeta lo marcado en el calendario")

    # La otra pestaña ha marcado un día y su aviso no ha llegado.
    other = before | mark(potions[1]) | mark("2026-04-01")
    b.eval(f"localStorage.setItem('{PREFIX}marks', {json.dumps(json.dumps(other))})")
    b.click(row(2, ".bought"))
    b.click(row(2, ".bought"))
    equal(stored_marks(b), other, "marcas de la otra pestaña conservadas")

    b.click(row(2, ".bought"))
    set_date(b, "to", "2027-01-03")
    equal(2 in rows(b), False, "la fila hecha desaparece al cambiar el rango")
    equal(rows(b), expected_rows(span[0], "2027-01-03", 1, potions), "resto de filas")

    b.click(row(1, ".name"))
    b.wait("document.querySelector('.copied')")
    equal(text(b, row(1, ".copied")), "Copiado", "aviso en la fila")
    equal(pasted(b), "Anillo", "nombre copiado desde la lista")

    # Con un atajo activo, el rango sigue al día de hoy al volver a la vista o a la página.
    b.click("[data-preset='7']")
    b.click("#tab-cal")
    b.eval("window.today = () => '2026-12-27'; 0")
    b.click("#tab-list")
    equal(date_range(b), ["2026-12-27", "2027-01-02"], "rango al volver otro día")
    b.eval("window.today = () => '2026-12-28'; document.dispatchEvent(new Event('visibilitychange'))")
    equal(date_range(b), ["2026-12-28", "2027-01-03"], "rango al volver a la página otro día")

    for preset, start in (("7", "2027-12-26"), ("30", "2027-12-03")):
        open_list(b, today=start)
        b.click(f"[data-preset='{preset}']")
        equal(date_range(b), [start, "2027-12-31"], f"{preset} días al final de los datos")
        equal(rows(b), expected_rows(start, "2027-12-31", 1), f"filas de {preset} días al final")


def check_list_states(b):
    b.block_api(True)
    b.viewport(1280, 800)
    status = "document.querySelector('#list-status').textContent"
    nothing = "No queda nada por comprar en estas fechas."
    open_list(b)
    b.eval("window.asked = 0; window.fetch = () => { asked++; return new Promise(() => {}); }; 0")
    set_date(b, "from", "2027-01-05")
    equal(text(b, "#list-status"), "La fecha «desde» es posterior a «hasta».", "fechas al revés")
    equal(rows(b), {}, "sin filas con las fechas al revés")
    for value in ("0002-01-01", "2030-01-01", ""):
        set_date(b, "from", value)
        equal(text(b, "#list-status"), "Elige fechas entre el 1 de enero de 2026 y el 31 de diciembre "
              "de 2027.", f"aviso con {value!r}")
        equal(rows(b), {}, f"sin filas con {value!r}")
    equal(b.eval("asked"), 0, "peticiones con fechas no válidas")

    week = dates_between(LIST_TODAY, "2027-01-01")
    open_list(b, {"marks": marks_for(week)})
    equal([text(b, "#list-status"), rows(b)], [nothing, {}], "todo comprado")
    b.screenshot(SHOTS / "lista-vacia.png")

    years = synthetic_years()
    del years[2026]["2026-12-28"]
    open_list(b, {"year:2026": years[2026]})
    equal(text(b, "#list-status"), "Faltan datos de 1 día de este rango: la lista no está completa.",
          "falta un día")
    equal(len(rows(b)) > 0, True, "filas aunque falte un día")
    years[2027] = {date: day for date, day in years[2027].items() if date > "2027-02-01"}
    missing = {"year:2026": years[2026], "year:2027": years[2027]}
    open_list(b, missing)
    equal(text(b, "#list-status"), "Faltan datos de 2 días de este rango: la lista no está completa.",
          "faltan dos días")
    open_list(b, missing | {"marks": marks_for(week)})
    equal(nothing in b.eval(status), False, "sin decir que no queda nada si faltan datos")

    # 2027 sin datos: 2026 está guardado, pero no se enseña una lista a medias.
    open_list(b, {"year:2027": "null"})
    b.wait(f"{status}.includes('No se han podido cargar')")
    equal(text(b, "#list-status p"), f"No se han podido cargar los datos de 2027. {OFFLINE}", "texto de error")
    equal(text(b, "#list-status button"), "Reintentar", "botón de error")
    equal(rows(b), {}, "sin lista parcial")
    equal(nothing in b.eval(status), False, "sin decir que no queda nada con un error")
    b.screenshot(SHOTS / "lista-error.png")
    b.eval(f"""window.fetch = () => new Promise(done => {{
        window.answer = () => done(new Response({json.dumps(json.dumps([{
            "date": date, "tribute": {"quantity": day["qty"], "item": {
                "ankama_id": day["id"], "name": day["name"], "subtype": day["subtype"]}}}
            for date, day in synthetic_years()[2027].items()]))})); }}); 0""")
    b.click("#list-status button")
    equal([text(b, "#list-status"), rows(b)], ["Cargando la lista…", {}], "cargando")
    equal(b.eval("document.activeElement.id"), "list-status", "foco tras reintentar")
    b.eval("answer()")
    b.wait("document.querySelector('.row')")
    equal([text(b, "#list-status"), rows(b)], ["", expected_rows(LIST_TODAY, "2027-01-01", 1)], "tras cargar")


def wait_until(condition, what, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise TimeoutError(what)
        time.sleep(0.05)


def import_file(b, path, accept=True):
    """Elige el archivo y espera a que la aplicación termine con él: deja un mensaje o se cancela."""
    b.answer_dialogs(accept)
    asked = len(b.dialogs)
    b.eval("document.querySelector('#backup-status').replaceChildren(); 0")
    b.set_file("#import-file", path)
    wait_until(lambda: len(b.dialogs) > asked or text(b, "#backup-status"), f"sin respuesta al importar {path}")
    equal(b.eval("document.querySelector('#import-file').value"), "", "campo de archivo vacío")


def check_export_import(b):
    b.block_api(True)
    b.viewport(1280, 800)
    first, second, third = (seeded_day(qty) for qty in (1, 2, 3))
    two = mark(first) | mark(second)
    seed(b, {"marks": two})
    folder = SHOTS / "descargas"
    folder.mkdir()
    b.downloads_to(folder)
    b.eval("window.today = () => '2027-03-04'; 0")
    equal([text(b, "#export"), text(b, "#import")], ["Exportar marcas", "Importar marcas"], "botones")
    equal(b.eval("document.querySelector('#import-file').accept"), ".json,application/json", "tipos admitidos")
    b.click("#export")
    saved = folder / "almanax-marcas-2027-03-04.json"
    wait_until(saved.exists, "no se descargó el archivo")
    data = json.loads(saved.read_text(encoding="utf-8"))
    equal([data["version"], len(data["marks"])], [1, 2], "versión y número de marcas")

    # El botón abre el selector de archivos; se intercepta porque sin ventana no se puede manejar.
    b.eval("""window.picked = 0; document.querySelector('#import-file')
        .addEventListener('click', e => { picked++; e.preventDefault(); }); 0""")
    b.click("#import")
    equal(b.eval("picked"), 1, "abre el selector de archivos")

    one = mark(third)
    seed(b, {"marks": one})
    question = "Ahora tienes 1 marca y el archivo trae 2. ¿Sustituir lo que tienes por lo del archivo?"
    import_file(b, saved, accept=False)
    equal(b.dialogs[-1], question, "texto de la confirmación")
    equal([stored_marks(b), is_bought(b, third), is_bought(b, first)], [one, True, False], "cancelar no cambia")
    equal(text(b, "#backup-status"), "", "sin mensaje al cancelar")

    # El mismo archivo otra vez: el campo se ha vaciado.
    import_file(b, saved)
    equal(b.dialogs[-1], question, "segunda confirmación")
    equal(stored_marks(b), two, "marcas sustituidas")
    equal([is_bought(b, date) for date in (first, second, third)], [True, True, False], "calendario repintado")
    equal(text(b, "#backup-status"), "Marcas importadas.", "mensaje de éxito")
    equal(b.eval("document.querySelector('#notice').hidden"), True, "sin aviso si todo concuerda")
    b.screenshot(SHOTS / "importado.png")

    broken = folder / "roto.json"
    broken.write_text("x", encoding="utf-8")
    asked = len(b.dialogs)
    import_file(b, broken)
    equal(text(b, "#backup-status p"),
          "El archivo no es una copia de marcas válida. No se ha cambiado nada.", "mensaje de error")
    equal([len(b.dialogs), stored_marks(b), is_bought(b, first)], [asked, two, True], "nada cambia")
    b.screenshot(SHOTS / "importar-error.png")
    b.click("#backup-status button")
    equal([text(b, "#backup-status"), b.eval("document.activeElement.id")], ["", "update"], "Entendido cierra el error")

    # Objetos que no tocan: uno del año a la vista y otro de un año guardado que no se ha abierto.
    seed(b, {"marks": {}})
    choose_year(b, 2026)
    wrong = ["2026-03-01", "2027-05-05"]
    other = folder / "otro.json"
    other.write_text(json.dumps({"version": 1, "marks": [
        {"date": date, "ankama_id": day["id"], "quantity": day["qty"]} for date, day in two.items()
    ] + [{"date": date, "ankama_id": 99, "quantity": 1} for date in wrong]}), encoding="utf-8")
    import_file(b, other)
    equal(stored_marks(b), two, "solo se guardan las que concuerdan")
    equal(b.eval("document.querySelector('#notice').hidden"), False, "aviso de marcas quitadas")
    equal(text(b, "#notice p"), "Se ha quitado la marca de estas fechas porque cambió el objeto o la "
          "cantidad: 1 de marzo de 2026, 5 de mayo de 2027", "fechas del aviso")
    b.screenshot(SHOTS / "importar-quitadas.png")

    # El mensaje largo no mueve los botones ni desborda, en ancho ni en móvil.
    for width in (1280, 900, 360):
        b.viewport(width, 800)
        place = """['export', 'import', 'tab-cal'].map(id => {
            const r = document.getElementById(id).getBoundingClientRect(); return [r.x, r.y]; })"""
        b.eval("document.querySelector('#backup-status').replaceChildren(); 0")
        before = b.eval(place)
        import_file(b, broken)
        equal(b.eval(place), before, f"botones quietos a {width}")
        equal(b.eval("document.documentElement.scrollWidth <= innerWidth"), True, f"sin desbordar a {width}")
    b.viewport(1280, 800)

    # La lista se repinta, y los botones funcionan con el teclado.
    open_list(b)
    b.eval("""window.picked = 0; document.querySelector('#import-file')
        .addEventListener('click', e => { picked++; e.preventDefault(); }); 0""")
    b.eval("document.querySelector('#export').focus()")
    b.key("Tab")
    b.key("Enter")
    equal(b.eval("picked"), 1, "Tab e Intro abren el selector")
    bought = folder / "semana.json"
    bought.write_text(json.dumps({"version": 1, "marks": [
        {"date": date, "ankama_id": sown()[date]["id"], "quantity": sown()[date]["qty"]}
        for date in dates_between(LIST_TODAY, "2027-01-01")]}), encoding="utf-8")
    import_file(b, bought)
    equal(rows(b), {}, "lista repintada")


LAYOUT = """(() => ({
    columns: getComputedStyle(document.querySelector('#grid')).gridTemplateColumns.split(' ').length,
    overflow: document.documentElement.scrollWidth - innerWidth,
    spilled: [...document.querySelectorAll('.day *, .row *')].filter(e => {
        if (!e.offsetParent) return false;
        const box = e.getBoundingClientRect(), day = e.closest('.day, .row').getBoundingClientRect();
        return box.left < day.left || box.right > day.right || e.scrollWidth > e.clientWidth + 1 && e.offsetWidth > 1 && e.clientWidth;
    }).map(e => e.className || e.tagName),
    short: [...document.querySelectorAll('button, label, select, input[type=date]')]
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
        for width, columns in ((1280, 7), (1100, 7), (900, 7), (899, 2), (700, 2), (600, 2), (360, 1)):
            b.viewport(width, 800)
            where = f"{width} {scheme}"
            layout = b.eval(LAYOUT)
            equal(layout["columns"], columns, f"columnas a {where}")
            if layout["overflow"] > 0:
                raise AssertionError(f"desborda {layout['overflow']} px a {where}")
            equal(layout["spilled"], [], f"contenido fuera de su celda a {where}")
            equal(layout["short"], [], f"controles de menos de 44 px a {where}")
            b.screenshot(SHOTS / f"calendario-{width}-{scheme}.png")
            b.click("#tab-list")
            b.click("[data-preset='year']")
            set_date(b, "from", "2026-01-01")  # los totales más largos posibles
            layout = b.eval(LAYOUT)
            if layout["overflow"] > 0:
                raise AssertionError(f"la lista desborda {layout['overflow']} px a {where}")
            equal(layout["spilled"], [], f"contenido fuera de su fila a {where}")
            equal(layout["short"], [], f"controles de la lista de menos de 44 px a {where}")
            lines = b.eval("""new Set([...document.querySelector('.row').children]
                .map(e => e.getBoundingClientRect()).map(r => Math.round((r.top + r.bottom) / 2))).size""")
            equal(lines, 2 if width < 760 else 1, f"líneas por fila a {where}")
            b.screenshot(SHOTS / f"lista-{width}-{scheme}.png")
            b.click("#tab-cal")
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
