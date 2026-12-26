# Almanax Tracker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un `index.html` que se abre con doble clic y muestra el calendario del Almanax de Dofus (2026 y 2027), permite marcar lo comprado y genera la lista de compra multiplicada por el número de personajes.

**Architecture:** Un solo archivo con HTML, CSS y un único `<script>`, ordenado en secciones: lógica pura, datos y guardado (con `storage` y `fetch` inyectables), interfaz y pruebas. Con `index.html?test` se ejecutan las pruebas sobre el mismo código que usa la aplicación y no se arranca la interfaz. Las herramientas de `tools/` (Python sin paquetes) solo sirven para verificar y no forman parte de la aplicación.

**Tech Stack:** HTML, CSS y JavaScript sin dependencias. Python 3.12 (solo biblioteca estándar) y Microsoft Edge sin ventana para verificar.

**Spec:** `docs/superpowers/specs/2026-12-26-almanax-tracker-design.md`

## Global Constraints

- La aplicación es un único `index.html` autónomo, abierto por `file://`. Sin dependencias, sin compilación, sin fuentes ni scripts externos.
- Interfaz en español, con `<html lang="es">`. Ningún texto lleva el carácter raya larga (U+2014).
- Plataforma de desarrollo: Windows 10. No instalar nada (no hay Node en este equipo). Si algo lo exigiera, preguntar al usuario.
- API: `https://api.dofusdu.de/dofus3/v1/es/almanax?range[from]=AAAA-MM-DD&range[to]=AAAA-MM-DD`. GET simple, **sin cabeceras propias** (OPTIONS responde 405). Máximo un año por petición.
- Claves de `localStorage` con prefijo `almanax-tracker:`.
- Fechas como texto `AAAA-MM-DD` en hora local. Prohibido `toISOString()` para obtener el día.
- Tipos: `equipment` = "Equipable", `consumables` = "Consumible", `resources` = "Recurso", cualquier otro = "Otro".
- Todo texto que venga de la API o de un archivo importado se pinta con `textContent`, nunca con `innerHTML`.
- Bonificación y kamas no se muestran. Fuera de alcance: cuentas, precios, inventario parcial, listas por personaje, otros idiomas, PWA.
- Diseño (aprobado): "a personal daily-use tool for a Dofus player, sober utility style, dial ENERGY 1 / RHYTHM 1 / MOTION 1". Antislop en modo durante **y** auditoría al final.
- Git no tiene identidad configurada. **No configurarla.** En cada paso "Commit", intentar el commit; si falla por identidad, dejar los archivos con `git add`, seguir y avisar al usuario al terminar.

## Datos comprobados en este equipo (2026-12-26)

- `msedge.exe` está en `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`. Python: `python` (3.12.10).
- Edge con `--headless=new --dump-dom --virtual-time-budget=10000` sobre `file://...?test` devuelve el DOM ya ejecutado, con ruta con espacios. En `file://` funcionan `localStorage` y `navigator.clipboard.writeText`.
- El protocolo DevTools funciona desde Python con un WebSocket escrito a mano (`socket`): arrancar con `--remote-debugging-port=0`, leer el puerto de `<perfil>/DevToolsActivePort`, pedir `/json/list`. Comprobados: `Emulation.setDeviceMetricsOverride` (360 px reales), `Network.setBlockedURLs` (hace fallar el `fetch`), clic con `Input.dispatchMouseEvent` y pegado con `Input.dispatchKeyEvent` + `commands:["paste"]`.
- API: un rango que cruza el final de los datos responde **200 con los días que hay** (2027-01-01 a 2027-12-31 devuelve 346 días, hasta 2027-12-12). Solo responde 404 si ningún día del rango tiene datos. Basta una petición por año; no hace falta pedir por meses. Un rango de más de un año responde 400.

## Review Focus

1. La aplicación abierta en dos pestañas: marcar en una no debe borrar lo marcado en la otra (Tarea 6).
2. Datos guardados corruptos o navegador que no deja guardar: no se sobrescriben las marcas en silencio; copia de seguridad y aviso visible (Tarea 3).
3. Fecha a medio teclear en "desde"/"hasta" (año 0002, o 2030): aviso, sin colgarse ni pedir datos (Tareas 4 y 7).
4. Aplicación abierta de un día para otro, y cambios de hora de marzo y octubre: "hoy" y los atajos siguen siendo correctos (Tareas 1 y 6).
5. Una actualización que devuelve menos días o 404: no borra datos ni marcas (Tarea 3).

## File Structure

- `index.html`: la aplicación entera y sus pruebas. Orden del `<script>`: `// Fechas`, `// Datos`, `// Marcas y guardado`, `// Lista`, `// Interfaz`, `// Pruebas`, arranque.
- `tools/run_tests.py`: ejecuta `index.html?test` en Edge sin ventana y devuelve código de salida.
- `tools/cdp.py`: controlador mínimo de Edge por DevTools (desde la Tarea 5).
- `tools/e2e.py`: comprobaciones de la interfaz en un navegador real (Tareas 5 a 8).
- `anti-slop/`: informes de la auditoría (Tarea 9).

Todas las tareas modifican `index.html` y cada una usa las firmas de las anteriores: se hacen **en orden, sin paralelizar**.

**Antes de las Tareas 5 a 9**, leer en `%USERPROFILE%\.claude\plugins\cache\anti-slop\antislop\4.0.1\skills\`: `antislop\SKILL.md`, `antislop-ui\SKILL.md`, `antislop-human\SKILL.md`, `antislop-layoutmobile\SKILL.md` y, para los textos, `antislop-copywriting\SKILL.md`. El modo ya está elegido: no volver a preguntar.

---

### Task 1: Arnés de pruebas y fechas

**Files:**
- Create: `index.html`, `tools/run_tests.py`

**Interfaces:**
- Produces (pruebas): `test(name, fn)` (fn puede ser async), `eq(actual, expected)` (compara `JSON.stringify`), `ok(cond, msg)`, `throws(fn)`. Con `location.search === '?test'` escribe en `<pre id="test-out">` una línea `FAIL <name>: <mensaje>` por fallo y al final `TESTS passed=N failed=M`.
- Produces (fechas): `YEARS = [2026, 2027]`, `ymd(d: Date): string`, `parseYmd(s): Date|null` (null si no es una fecha real), `addDays(s, n): string`, `datesBetween(from, to): string[]` (incluidos; `[]` si from > to), `monthGrid(year, month0): (string|null)[]` (lunes primero, longitud múltiplo de 7), `initialView(today: string): {year, month}` (month 0..11), `presetRange(kind: '7'|'30'|'year', today: string): {from, to}`.

- [ ] **Step 1: Escribir `tools/run_tests.py`**

Construye la URL con `pathlib.Path(...).resolve().as_uri() + "?test"`, lanza Edge con `--headless=new --disable-gpu --no-first-run --user-data-dir=<temporal> --virtual-time-budget=10000 --dump-dom`, extrae `#test-out`, deshace las entidades HTML y lo imprime. Sale con 1 si `failed>0` o si no aparece la línea `TESTS` (así un error de sintaxis también falla).

- [ ] **Step 2: Escribir `index.html` con el esqueleto, el arnés y estas pruebas**

```js
test('ymd usa la hora local', () => eq(ymd(new Date(2026, 0, 1, 0, 30)), '2026-01-01'));
test('parseYmd rechaza fechas imposibles', () => { eq(parseYmd('2026-02-30'), null); eq(parseYmd('26-1-1'), null); });
test('addDays cruza año y cambios de hora', () => {
  eq(addDays('2026-12-31', 1), '2027-01-01');
  eq(addDays('2026-03-28', 2), '2026-03-30');
  eq(addDays('2026-10-24', 2), '2026-10-26');
});
test('datesBetween incluye extremos', () => {
  eq(datesBetween('2026-12-31', '2027-01-01'), ['2026-12-31', '2027-01-01']);
  eq(datesBetween('2027-01-02', '2027-01-01'), []);
  eq(datesBetween('2026-01-01', '2026-12-31').length, 365);
});
test('monthGrid empieza en lunes', () => {
  const g = monthGrid(2026, 11); // 1 de diciembre de 2026 es martes
  eq(g.slice(0, 2), [null, '2026-12-01']); eq(g.length % 7, 0); eq(g.filter(Boolean).length, 31);
});
test('initialView se ajusta a los años disponibles', () => {
  eq(initialView('2026-12-26'), {year: 2026, month: 11});
  eq(initialView('2025-05-01'), {year: 2026, month: 0});
  eq(initialView('2028-05-01'), {year: 2027, month: 11});
});
test('presetRange', () => {
  eq(presetRange('7', '2026-12-26'), {from: '2026-12-26', to: '2027-01-01'});
  eq(presetRange('30', '2026-12-26'), {from: '2026-12-26', to: '2027-01-24'});
  eq(presetRange('year', '2026-12-26'), {from: '2026-12-26', to: '2026-12-31'});
});
```

- [ ] **Step 3: Verificar que fallan.** Run: `python tools/run_tests.py`. Expected: líneas `FAIL ... is not defined`, `failed=7`, salida 1.
- [ ] **Step 4: Implementar las funciones de fechas.** Aritmética con `new Date(y, m, d)` (nunca sumando milisegundos).
- [ ] **Step 5: Verificar.** Run: `python tools/run_tests.py`. Expected: `TESTS passed=7 failed=0`, salida 0.
- [ ] **Step 6: Commit.** `git add index.html tools/run_tests.py; git commit -m "feat: arnés de pruebas y fechas"`

---

### Task 2: Datos del Almanax

**Files:**
- Modify: `index.html` (secciones `// Datos` y `// Pruebas`)

**Interfaces:**
- Consumes: `parseYmd`.
- Produces:
  - `Day = {date, id, name, subtype, icon, qty}`; `Days = {[date]: Day}`.
  - `typeLabel(subtype): string`
  - `normalizeDays(list): Days` (de la respuesta de la API: `tribute.item.ankama_id/name/subtype/image_urls.icon`, `tribute.quantity`; ignora entradas sin fecha válida, id, nombre o cantidad entera positiva).
  - `fetchYear(year, fetchFn = fetch): Promise<Days>` (404 devuelve `{}`; otro estado no correcto, o cuerpo que no es una lista, lanza `Error`).
  - `mergeYear(old: Days, fresh: Days): Days`

- [ ] **Step 1: Escribir las pruebas**

```js
const apiDay = (date, id, qty, subtype = 'resources') => ({date, tribute: {quantity: qty,
  item: {ankama_id: id, name: 'Objeto ' + id, subtype, image_urls: {icon: 'i' + id + '.png'}}}});
const reply = (status, body) => ({ok: status === 200, status, json: async () => body});

test('typeLabel', () => eq(['equipment','consumables','resources','quest'].map(typeLabel),
  ['Equipable','Consumible','Recurso','Otro']));
test('normalizeDays convierte e ignora lo incompleto', () => {
  eq(normalizeDays([apiDay('2026-01-01', 5, 3), {date: '2026-01-02'}]),
    {'2026-01-01': {date: '2026-01-01', id: 5, name: 'Objeto 5', subtype: 'resources', icon: 'i5.png', qty: 3}});
});
test('fetchYear pide el año sin opciones ni cabeceras', async () => {
  let args; await fetchYear(2027, async (...a) => { args = a; return reply(200, []); });
  eq(args, ['https://api.dofusdu.de/dofus3/v1/es/almanax?range[from]=2027-01-01&range[to]=2027-12-31']);
});
test('fetchYear: 404 es vacío, 500 es error', async () => {
  eq(await fetchYear(2027, async () => reply(404, {})), {});
  let failed = false; await fetchYear(2027, async () => reply(500, {})).catch(() => failed = true); ok(failed);
});
test('mergeYear no pierde fechas antiguas', () => {
  const old = normalizeDays([apiDay('2027-01-01', 1, 1), apiDay('2027-01-02', 2, 2)]);
  const m = mergeYear(old, normalizeDays([apiDay('2027-01-01', 9, 9)]));
  eq([m['2027-01-01'].id, m['2027-01-02'].id], [9, 2]); eq(mergeYear(old, {}), old);
});
```

- [ ] **Step 2: Verificar que fallan.** Run: `python tools/run_tests.py`. Expected: `passed=7 failed=5`.
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Verificar.** Expected: `TESTS passed=12 failed=0`.
- [ ] **Step 5: Commit.** `git commit -am "feat: lectura de datos del Almanax"`

---

### Task 3: Marcas, personajes, guardado, exportar e importar

**Files:**
- Modify: `index.html` (secciones `// Marcas y guardado` y `// Pruebas`)

**Interfaces:**
- Consumes: `Day`, `Days`, `fetchYear`, `mergeYear`, `parseYmd`.
- Produces:
  - `Marks = {[date]: {id, qty}}` (`qty` por personaje).
  - `setMark(marks, day: Day, bought: boolean): Marks` (copia nueva)
  - `reconcile(marks, days: Days): {marks, removed: string[]}` (quita marcas cuya fecha está en `days` con otro `id` u otra `qty`; una fecha que no está en `days` se conserva)
  - `parseCharacters(text, previous: number): number` (entero de 1 a 999; si no, `previous`. El tope 999 es decisión del plan)
  - `createStore(getStorage: () => Storage)` con `loadMarks()`, `saveMarks(m)`, `loadChars()`, `saveChars(n)`, `loadYear(y): Days|null`, `saveYear(y, days)` y la propiedad `problem: ''|'unavailable'|'corrupt'`. Claves: `almanax-tracker:marks`, `:chars`, `:year:2026`, `:marks-backup` (todas con el prefijo). Si el almacenamiento no existe o lanza, sigue en memoria y pone `problem`.
  - `updateYear(year, store, fetchFn): Promise<Days>` (fetch, fusiona con lo guardado, guarda y devuelve; si el fetch falla, lanza sin tocar lo guardado)
  - `exportMarks(marks): string` con la forma `{"version":1,"marks":[{"date","ankama_id","quantity"}]}`
  - `importMarks(text): Marks` (lanza `Error('El archivo no es una copia de marcas válida.')` si algo no cuadra; todo o nada)

- [ ] **Step 1: Escribir las pruebas**

```js
const D = (date, id, qty) => ({date, id, name: 'Objeto ' + id, subtype: 'resources', icon: '', qty});
const memStorage = (init = {}) => { const m = {...init}; return {m,
  getItem: k => k in m ? m[k] : null, setItem: (k, v) => { m[k] = String(v); }, removeItem: k => { delete m[k]; }}; };
const P = 'almanax-tracker:';

test('setMark marca por fecha sin mutar', () => {
  const a = {}, b = setMark(a, D('2026-01-01', 5, 3), true);
  eq(a, {}); eq(b, {'2026-01-01': {id: 5, qty: 3}}); eq(setMark(b, D('2026-01-01', 5, 3), false), {});
});
test('reconcile quita solo lo que cambió', () => {
  const marks = {'2026-01-01': {id: 1, qty: 1}, '2026-01-02': {id: 2, qty: 2}, '2026-01-03': {id: 3, qty: 3}, '2026-01-04': {id: 4, qty: 4}};
  const r = reconcile(marks, {'2026-01-01': D('2026-01-01', 1, 1), '2026-01-02': D('2026-01-02', 9, 2), '2026-01-03': D('2026-01-03', 3, 5)});
  eq(r.removed, ['2026-01-02', '2026-01-03']); eq(Object.keys(r.marks), ['2026-01-01', '2026-01-04']);
});
test('parseCharacters', () => eq(['8', '1', '', '0', '-2', '2.5', 'abc', '1000'].map(t => parseCharacters(t, 4)),
  [8, 1, 4, 4, 4, 4, 4, 4]));
test('store guarda y recupera', () => {
  const s = memStorage(), a = createStore(() => s); a.saveMarks({'2026-01-01': {id: 1, qty: 2}}); a.saveChars(3);
  const b = createStore(() => s); eq(b.loadMarks(), {'2026-01-01': {id: 1, qty: 2}}); eq(b.loadChars(), 3);
  eq(createStore(() => memStorage()).loadChars(), 1); ok(Object.keys(s.m).every(k => k.startsWith(P)));
});
test('marcas corruptas: copia de seguridad y aviso', () => {
  const s = memStorage({[P + 'marks']: '{roto'}), st = createStore(() => s);
  eq(st.loadMarks(), {}); eq(st.problem, 'corrupt'); eq(s.m[P + 'marks-backup'], '{roto');
});
test('almacenamiento que lanza: sigue en memoria', () => {
  const st = createStore(() => { throw new Error('denegado'); });
  st.saveMarks({'2026-01-01': {id: 1, qty: 1}}); eq(st.problem, 'unavailable'); eq(st.loadMarks(), {'2026-01-01': {id: 1, qty: 1}});
});
test('updateYear conserva datos si falla o llega menos', async () => {
  const st = createStore(((s) => () => s)(memStorage())); st.saveYear(2027, {'2027-01-01': D('2027-01-01', 1, 1)});
  await updateYear(2027, st, async () => reply(500, {})).catch(() => {}); eq(st.loadYear(2027)['2027-01-01'].id, 1);
  await updateYear(2027, st, async () => reply(404, {})); eq(st.loadYear(2027)['2027-01-01'].id, 1);
});
test('exportar e importar', () => {
  const m = {'2026-01-01': {id: 5, qty: 3}};
  eq(JSON.parse(exportMarks(m)), {version: 1, marks: [{date: '2026-01-01', ankama_id: 5, quantity: 3}]});
  eq(importMarks(exportMarks(m)), m);
});
test('importar rechaza todo el archivo', () => {
  const good = {date: '2026-01-01', ankama_id: 5, quantity: 3};
  ['x', 'null', '{}', JSON.stringify({version: 2, marks: []}),
   JSON.stringify({version: 1, marks: [good, {...good, date: '2026-02-30'}]}),
   JSON.stringify({version: 1, marks: [{...good, quantity: '3'}]})].forEach(t => throws(() => importMarks(t)));
});
```

- [ ] **Step 2: Verificar que fallan.** Run: `python tools/run_tests.py`. Expected: `passed=12 failed=9`.
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Verificar.** Expected: `TESTS passed=21 failed=0`.
- [ ] **Step 5: Commit.** `git commit -am "feat: marcas, guardado y copia de seguridad"`

---

### Task 4: Lógica de la lista de compra

**Files:**
- Modify: `index.html` (secciones `// Lista` y `// Pruebas`)

**Interfaces:**
- Consumes: `datesBetween`, `parseYmd`, `YEARS`, `Days`, `Marks`, `setMark`.
- Produces:
  - `rangeProblem(from, to): ''|'invalid'|'order'` (`invalid` si alguna no es fecha real o cae fuera de 2026-01-01 a 2027-12-31)
  - `buildList(days, marks, from, to, chars, done = {}): {rows: Row[], missing: number}` con `Row = {id, name, subtype, icon, total, dates: string[], done: boolean}`, ordenadas por primera fecha. `done = {[id]: string[]}` son las fechas que marcó una fila en esta sesión. Por objeto: si quedan días pendientes, fila sin hacer con solo esos; si no quedan y siguen marcadas fechas de `done[id]`, fila hecha con esas; si no, no hay fila.
  - `setDates(marks, days, dates: string[], bought: boolean): Marks`

- [ ] **Step 1: Escribir las pruebas**

```js
const week = () => ({'2026-01-01': D('2026-01-01', 1, 2), '2026-01-02': D('2026-01-02', 2, 5), '2026-01-03': D('2026-01-03', 1, 3)});

test('suma por objeto y multiplica', () => {
  const r = buildList(week(), {}, '2026-01-01', '2026-01-04', 3);
  eq(r.rows.map(x => [x.id, x.total, x.dates.length, x.done]), [[1, 15, 2, false], [2, 15, 1, false]]);
  eq(r.missing, 1);
});
test('excluye los días comprados', () => {
  const r = buildList(week(), {'2026-01-01': {id: 1, qty: 2}}, '2026-01-01', '2026-01-03', 1);
  eq(r.rows.map(x => [x.id, x.total]), [[2, 5], [1, 3]]);
});
test('marcar fila y deshacer solo lo que marcó', () => {
  const days = week(), before = {'2026-01-01': {id: 1, qty: 2}};
  const dates = buildList(days, before, '2026-01-01', '2026-01-03', 1).rows.find(x => x.id === 1).dates;
  eq(dates, ['2026-01-03']);
  const marked = setDates(before, days, dates, true);
  const row = buildList(days, marked, '2026-01-01', '2026-01-03', 2, {1: dates}).rows.find(x => x.id === 1);
  eq([row.done, row.total, row.dates], [true, 6, ['2026-01-03']]);
  eq(setDates(marked, days, dates, false), before);
});
test('una fecha desmarcada en el calendario vuelve como pendiente', () => {
  const r = buildList(week(), {'2026-01-01': {id: 1, qty: 2}}, '2026-01-01', '2026-01-03', 1, {1: ['2026-01-01', '2026-01-03']});
  const row = r.rows.find(x => x.id === 1); eq([row.done, row.dates], [false, ['2026-01-03']]);
});
test('rangeProblem', () => {
  eq(rangeProblem('2026-01-01', '2027-12-31'), '');
  eq(rangeProblem('2026-01-02', '2026-01-01'), 'order');
  ['', '0002-01-01', '2030-01-01'].forEach(f => eq(rangeProblem(f, '2026-01-01'), 'invalid'));
});
```

- [ ] **Step 2: Verificar que fallan.** Expected: `passed=21 failed=5`.
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Verificar.** Expected: `TESTS passed=26 failed=0`.
- [ ] **Step 5: Commit.** `git commit -am "feat: cálculo de la lista de compra"`

---

### Task 5: Página, estilo y calendario (solo lectura)

**Files:**
- Modify: `index.html` (marcado, CSS, `// Interfaz`)
- Create: `tools/cdp.py`, `tools/e2e.py`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces:
  - DOM: `header` (h1 "Almanax Tracker", `#chars`, `#update`, `#export`, `#import`, `#import-file` oculto), `nav` (`#tab-cal`, `#tab-list` con `aria-pressed`), `main` (`#view-cal` con `#year`, `#prev`, `#month-title`, `#next`, `#today`, `#status`, `#grid`; `#view-list`), `footer`, `#notice`, `#storage-warning`, `#live` (`aria-live="polite"`). Celda: `.day[data-date]` con icono, `button.name`, cantidad `.qty` (texto `×N`), `.type`, `label` con `input.bought` y el texto "Comprado".
  - JS: `state = {view, year, month, chars, marks, years: {[y]: {status: 'idle'|'loading'|'ready'|'error', days, error}}, done, from, to}`, `ensureYear(y): Promise<void>` (caché primero, sin red; si no hay, `updateYear`), `render()`, `today(): string` (se calcula en cada llamada, no se guarda).
  - `cdp.py`: clase `Browser` (gestor de contexto, perfil temporal nuevo) con `open(url)`, `eval(js)` (espera promesas), `click(selector)` (ratón real), `key(name)`, `viewport(w, h)`, `scheme('light'|'dark')`, `block_api(on)`, `screenshot(path)`, `errors` (excepciones y `console.error`).
  - `e2e.py`: `python tools/e2e.py [nombre]`; una función `check_<nombre>(b)` por comprobación, `seed(b, extra={})` que guarda en `localStorage` datos sintéticos de todas las fechas de 2026 y 2027 (`id = 1 + índice % 5`, `qty = id`, subtipos en ciclo) y recarga. Imprime `OK`/`FAIL` por comprobación y sale con 1 si alguna falla. Capturas en una carpeta temporal cuya ruta imprime.

**Decisiones de diseño (escribir cada motivo en un comentario CSS de una línea, R-31):**

| Elemento | Valor | Motivo |
|---|---|---|
| Tipografía | `system-ui, "Segoe UI", sans-serif`; cifras `tabular-nums` | Sin red ni fuentes externas; cifras alineadas |
| Claro: `--bg --surface --text --muted --line --accent --warn` | `#f4f2ec #ffffff #1d1c19 #55524a #7d796d #7a4b00 #8a1c1c` | Papel de agenda y un solo acento ocre (kamas) |
| Oscuro (mismo orden) | `#171613 #22211d #ecebe6 #b4b1a7 #807c72 #f0b54a #ff9d94` | Mismo carácter; texto AA |
| Motivo de identidad | La cantidad `×N`, grande y en negrita, igual en calendario y lista | Es el dato que se viene a buscar |
| Foco por pantalla | Hoy: borde de 2 px en `--accent` y la palabra "Hoy" | Se distingue sin depender del color |
| Acento | Solo hoy, foco de teclado y vista activa | Acento deliberado |
| Forma | Radio 4 px en celdas, 6 px en controles; sin sombras, degradados ni iconos propios | Utilidad sobria |
| Tema | `prefers-color-scheme`, sin botón | El diseño aprobado dice "según el sistema" |
| Movimiento | Solo cambios de `hover`/`active` | MOTION 1 |

Base: `cursor: pointer` en botones, `select`, casillas y sus etiquetas; `not-allowed` en desactivados; `:focus-visible` con contorno de 2 px; controles de al menos 44 px; `img` de 32x32 con `width`/`height` y `alt=""`, que con `onerror` queda invisible sin perder su hueco. Por debajo de 900 px, `#grid` es una lista vertical sin celdas vacías y cada día muestra su día de la semana.

**Textos exactos:** "Cargando el calendario de {año}…", "No se han podido cargar los datos de {año}. Comprueba tu conexión." con botón "Reintentar", "Sin datos todavía", "Personajes", "Actualizar datos", "Exportar marcas", "Importar marcas", "Calendario", "Lista de compra", "Hoy"; pie: "Datos de dofusdu.de. Tus marcas se guardan solo en este navegador."

- [ ] **Step 1: Escribir `cdp.py` y `e2e.py` con estas comprobaciones**
  - `check_calendar`: con `seed`, el mes y año mostrados son los de hoy (ajustados a 2026/2027); la celda de hoy lleva "Hoy"; hay una `.day` por día del mes; la primera cae en la columna de su día de la semana; `#prev`/`#next` pasan de diciembre 2026 a enero 2027 y vuelven, y quedan desactivados en enero 2026 y diciembre 2027; `#year` cambia de año; `#today` vuelve.
  - `check_states`: con `block_api(True)` y sin datos, aparece el texto de error y "Reintentar"; al desbloquear y pulsarlo se pinta el calendario (datos reales). Con un año sembrado sin el día 1, esa celda dice "Sin datos todavía". Con datos sembrados y la API bloqueada, funciona.
  - `check_layout`: a 1280x800 la rejilla tiene 7 columnas; a 360x800 una; en ambos `document.documentElement.scrollWidth <= innerWidth`; botones y etiquetas miden al menos 44 px de alto; en `light` y `dark`, contraste calculado de `--text`, `--muted`, `--accent`, `--warn` sobre `--bg` y `--surface` >= 4.5.
  - Todas: `b.errors` vacío.
- [ ] **Step 2: Verificar que fallan.** Run: `python tools/e2e.py`. Expected: `FAIL calendar`, `FAIL states`, `FAIL layout`.
- [ ] **Step 3: Implementar marcado, CSS, `ensureYear` y `render` del calendario.** En esta tarea se crean en la cabecera solo los controles que ya funcionan; `#chars`, `#update`, `#export`, `#import` y las pestañas los añade la tarea que les da función (R-26).
- [ ] **Step 4: Verificar.** Run: `python tools/run_tests.py` y `python tools/e2e.py`. Expected: 26 pruebas y 3 `OK`. Abrir con Read las capturas claras, oscuras, anchas y estrechas y corregir lo que se vea mal.
- [ ] **Step 5: Commit.** `git add index.html tools; git commit -m "feat: calendario del Almanax"`

---

### Task 6: Copiar, marcar, personajes y actualizar

**Files:**
- Modify: `index.html`, `tools/e2e.py`

**Interfaces:**
- Consumes: `setMark`, `parseCharacters`, `reconcile`, `updateYear`, `createStore`, `state`, `render`.
- Produces: `copyName(text, element): Promise<'api'|'fallback'|'manual'>` (1. `navigator.clipboard.writeText`; 2. `textarea` temporal y `execCommand('copy')`; 3. seleccionar el texto de `element`), `setMarks(marks)` (asigna, guarda y repinta), `refresh()`.

**Textos exactos:** "Copiado" (junto al nombre unos 2 s y en `#live`), "Pulsa Ctrl+C para copiar", "Cambiar el número no desmarca lo ya comprado.", "Actualizando…", "Datos actualizados.", "No se han podido actualizar los datos. Se conservan los anteriores." con "Reintentar", "Se ha quitado la marca de estas fechas porque cambió el objeto o la cantidad: {fechas}" con "Entendido", "El navegador no permite guardar. Las marcas se perderán al cerrar la página.", "No se han podido leer las marcas guardadas. Se ha conservado una copia en el almacenamiento del navegador."

- [ ] **Step 1: Añadir comprobaciones a `e2e.py`**
  - `check_copy`: clic en `button.name` muestra "Copiado", y pegar en un `input` temporal da el nombre exacto, sin cantidad. Con `writeText` sustituido por uno que rechaza, sigue copiando (`fallback`); con además `execCommand` devolviendo `false`, `getSelection().toString()` es el nombre y aparece "Pulsa Ctrl+C".
  - `check_marks`: marcar un día; la celda tiene clase `is-bought` y el nombre tachado; tras recargar sigue; desmarcar y recargar, ya no. Con Tab se llega a la casilla y Espacio la cambia, y el foco se queda en ella tras repintar.
  - `check_chars`: con 3, `.qty` de un día de cantidad 2 es `×6`; escribir `0` o vaciar el campo no cambia las cantidades; tras recargar es 3; las marcas siguen.
  - `check_two_tabs`: escribir otra marca en `localStorage` y lanzar `new StorageEvent('storage', {key: 'almanax-tracker:marks'})`; la celda aparece marcada y, al marcar otra, quedan las dos guardadas.
  - `check_update`: con `block_api(True)`, "Actualizar datos" muestra el error y los nombres siguen; sin bloqueo, con datos sembrados (distintos de los reales) y un día marcado, aparece el aviso con esa fecha y la marca desaparece.
  - `check_storage_warning`: con `marks` = `{roto`, `#storage-warning` es visible.
- [ ] **Step 2: Verificar que fallan.** Expected: las 6 nuevas en `FAIL`.
- [ ] **Step 3: Implementar.** `refresh` desactiva `#update` mientras trabaja, vuelve a pedir los años cargados y aplica `reconcile` sobre las marcas **actuales** al terminar (no sobre una copia tomada antes). `reconcile` se aplica también cada vez que se cargan datos de un año. Escuchar `storage` (recargar marcas y personajes) y `visibilitychange` (repintar, para que "hoy" no quede viejo).
- [ ] **Step 4: Verificar.** Run: `python tools/run_tests.py; python tools/e2e.py`. Expected: todo `OK`.
- [ ] **Step 5: Commit.** `git commit -am "feat: copiar, marcar, personajes y actualizar"`

---

### Task 7: Vista "Lista de compra"

**Files:**
- Modify: `index.html`, `tools/e2e.py`

**Interfaces:**
- Consumes: `buildList`, `setDates`, `rangeProblem`, `presetRange`, `ensureYear`, `copyName`, `setMarks`, `typeLabel`.
- Produces: `#tab-cal`/`#tab-list`, `#from`, `#to` (`type="date"`, `min="2026-01-01"`, `max="2027-12-31"`, con etiquetas "Desde" y "Hasta"), botones `[data-preset="7|30|year"]`, `#list-status`, `#list-body` con `.row[data-id]` (casilla, icono, `button.name`, tipo, `×total`, "1 día"/"N días").

**Textos exactos:** "7 días", "30 días", "Fin de año", "Cargando la lista…", "No queda nada por comprar en estas fechas", "Faltan datos de {n} días de este rango: la lista no está completa." (singular: "de 1 día"), "La fecha «desde» es posterior a «hasta».", "Elige fechas entre el 1 de enero de 2026 y el 31 de diciembre de 2027."

- [ ] **Step 1: Añadir comprobaciones a `e2e.py`**
  - `check_list`: al abrir la pestaña el rango es el de 7 días desde hoy y los totales coinciden con la suma de los datos sembrados por los personajes; los atajos ponen las fechas de `presetRange`; marcar una fila la deja hecha y visible y marca sus días en el calendario; desmarcarla devuelve exactamente las marcas anteriores; cambiar el rango hace desaparecer las filas hechas; el nombre se copia.
  - `check_list_states`: "desde" posterior a "hasta" muestra su aviso sin filas; `0002-01-01` muestra el de fechas; con todo marcado aparece "No queda nada por comprar"; con días sin sembrar aparece "Faltan datos"; con un año sin datos y la API bloqueada aparece el error con "Reintentar" y **no** se muestra lista parcial ni "No queda nada".
  - Ampliar `check_layout` a la vista de lista (360 px sin desbordamiento, ambos temas).
- [ ] **Step 2: Verificar que fallan.** Expected: `FAIL list`, `FAIL list_states`, `FAIL layout`.
- [ ] **Step 3: Implementar.** `state.done` se vacía al cambiar el rango. Si el atajo activo es uno de los tres, el rango se recalcula con `today()` al volver a la pestaña. Solo se llama a `ensureYear` si `rangeProblem` devuelve `''`. A 360 px cada fila se reparte en dos líneas.
- [ ] **Step 4: Verificar.** Run: `python tools/run_tests.py; python tools/e2e.py`. Expected: todo `OK`; revisar las capturas.
- [ ] **Step 5: Commit.** `git commit -am "feat: lista de compra"`

---

### Task 8: Exportar e importar en la interfaz

**Files:**
- Modify: `index.html`, `tools/e2e.py`, `tools/cdp.py`

**Interfaces:**
- Consumes: `exportMarks`, `importMarks`, `reconcile`, `setMarks`.
- Produces: `#export` descarga `almanax-marcas-AAAA-MM-DD.json` (fecha de `today()`); `#import` abre `#import-file` (`accept=".json,application/json"`, se vacía tras cada uso para poder repetir el archivo). En `cdp.py`: `downloads_to(dir)`, `set_file(selector, path)`, `answer_dialogs(accept: bool)` que además guarda el texto del diálogo.

**Textos exactos:** confirmación (`confirm`): "Ahora tienes {a} marcas. El archivo trae {b}. ¿Sustituir las actuales?"; éxito: "Marcas importadas."; error: "El archivo no es una copia de marcas válida. No se ha cambiado nada."

- [ ] **Step 1: Añadir `check_export_import`:** exportar con 2 marcas y leer el JSON descargado (versión 1, 2 entradas); borrar marcas, importar ese archivo aceptando y ver las 2; cancelar deja todo igual y el diálogo dice las dos cifras; un archivo `x` muestra el error y no cambia nada; importar una marca cuyo `ankama_id` no coincide con los datos muestra el aviso de marca quitada.
- [ ] **Step 2: Verificar que falla.** Run: `python tools/e2e.py export_import`. Expected: `FAIL`.
- [ ] **Step 3: Implementar.** Descarga con `Blob` y `a[download]`.
- [ ] **Step 4: Verificar.** Run: `python tools/run_tests.py; python tools/e2e.py`. Expected: todo `OK`.
- [ ] **Step 5: Commit.** `git commit -am "feat: exportar e importar marcas"`

---

### Task 9: Auditoría antislop y entrega

**Files:**
- Create: `anti-slop/audit-001-AAAA-MM-DD.md` (lo exige el modo "después" de antislop; numerar `002` si ya existe)
- Modify: `index.html` (solo lo aprobado)

- [ ] **Step 1: Volver a leer las skills antislop y auditar lo construido** con las capturas, el código y `python tools/e2e.py`. Cada hallazgo lleva número, regla `R-XX`, prioridad (Hard Gate = HIGH, Purpose-Gate = MEDIUM, Quality Locks = LOW) y motivo en una línea. No modificar nada todavía. Si el contraste no se puede medir con la herramienta de `antislop-human`, usar `check_layout`.
- [ ] **Step 2: Parar y preguntar al usuario qué números corregir.** Lo que no mencione no se toca.
- [ ] **Step 3: Corregir lo aprobado** (con prueba si cambia comportamiento) y añadir el informe de seguimiento al mismo archivo.
- [ ] **Step 4: Verificación completa.** Run: `python tools/run_tests.py; python tools/e2e.py`. Buscar U+2014 en `index.html` (herramienta Grep, patrón `\x{2014}`): sin resultados. Buscar `toISOString|innerHTML`: sin resultados fuera de las pruebas.
- [ ] **Step 5: Comprobación a mano con doble clic** (la hace el usuario o quien pueda ver su navegador; el modo sin ventana no la sustituye): abrir `index.html` desde el Explorador; cargar datos reales, cambiar de mes y año, copiar un nombre y pegarlo en el Bloc de notas, marcar, cambiar personajes, usar la lista, exportar, importar, recargar y ver que todo sigue; desconectar la red y recargar; recorrer con Tab. Anotar el resultado de cada punto; lo no probado se declara como no probado.
- [ ] **Step 6: Delivery Gate completo** de `antislop\SKILL.md`: los 4 bloques, una línea PASS/FAIL por punto con su evidencia, incluida la lista de clics de R-35. Para R-21 citar que el diseño aprobado pide tema según el sistema. Con cualquier FAIL no se entrega: corregir y repetir.
- [ ] **Step 7: Commit.** `git add index.html anti-slop; git commit -m "chore: auditoría antislop"`
