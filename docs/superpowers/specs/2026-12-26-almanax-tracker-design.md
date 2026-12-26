# Almanax Tracker: documento de diseño

Fecha: 2026-12-26. Estado: aprobado por el usuario, incluida la dirección de diseño.

Cómo leer las marcas:

- **[PEDIDO]**: lo pidió el usuario.
- **[NUESTRO]**: decisión nuestra, que el usuario puede cambiar.
- **[DATO]**: hecho sobre la fuente de datos o el navegador.

## 1. Intención y porqué

**[PEDIDO]** Una aplicación, hecha usando superpowers, que funcione como calendario con todos los recursos del Almanax de Dofus y las cantidades necesarias para todos los días del año, donde se pueda marcar si cada recurso ya está comprado.

El usuario no ha dado más motivo que ese. **[NUESTRO]** Lo interpretamos como una herramienta personal de uso diario para preparar las compras del Almanax: mirar qué toca, cuánto hay que comprar y no comprar dos veces lo mismo.

## 2. Objetivos, no objetivos y anti objetivos

### Objetivos

1. **[PEDIDO]** Calendario con el recurso y la cantidad de cada día del año.
2. **[PEDIDO]** Marcar si el recurso de ese día ya está comprado.
3. **[PEDIDO]** Indicar si el objeto es equipable, consumible o recurso.
4. **[PEDIDO]** Mostrar la cantidad que hay que comprar, con una opción para multiplicarla por el número de personajes que hacen el Almanax.
5. **[PEDIDO]** Al hacer clic en el nombre del objeto, se copia automáticamente.
6. **[PEDIDO]** Aplicar las reglas de diseño antislop durante la construcción y hacer una auditoría antislop al final.

### No objetivos **[NUESTRO]**

- Cuentas de usuario, servidor propio o sincronización entre dispositivos.
- Precios de mercado, coste estimado o beneficio en kamas.
- Inventario parcial ("tengo 3 de 10"). La marca es sí o no, por día.
- Listas de compra distintas por personaje. Hay un solo número global de personajes.
- Otros idiomas además del español.
- Aplicación instalable o PWA.

### Anti objetivos (cosas que harían fracasar el producto) **[NUESTRO]**

- Perder las marcas sin aviso ni forma de recuperarlas.
- Mostrar una cantidad equivocada: día desplazado por zona horaria, multiplicador mal aplicado o días comprados sumados en la lista.
- Que haya que instalar algo o usar una terminal para abrirla.
- Adornos que estorben: portada, animaciones decorativas, tarjetas de estadísticas que nadie pidió.

## 3. Restricciones

- **[NUESTRO]** Un solo `index.html` autónomo, que se abre con doble clic (`file://`). HTML, CSS y JavaScript sin dependencias, sin paso de compilación, sin fuentes ni scripts externos.
- **[NUESTRO]** Interfaz en español.
- **[DATO]** Fuente de datos: API pública de dofusdu.de.
  - Un día: `GET https://api.dofusdu.de/dofus3/v1/es/almanax/{AAAA-MM-DD}`
  - Un rango: `GET https://api.dofusdu.de/dofus3/v1/es/almanax?range[from]=AAAA-MM-DD&range[to]=AAAA-MM-DD`
  - Máximo aproximado de 365 días por petición.
  - Campos: `date`, `bonus { description, type { id, name } }`, `reward_kamas`, `tribute { quantity, item { ankama_id, name, subtype, image_urls { icon, sd } } }`.
  - CORS con `*`, pero solo para un GET simple: no añadir cabeceras propias, porque OPTIONS responde 405.
  - Comprobado el 2026-12-26: hay datos del 2026-01-01 al 2027-12-12. Del 2027-12-13 al 2027-12-31 responde 404.
  - Valores de `subtype` vistos: `resources`, `equipment`, `consumables`.
- **[DATO]** Los datos guardados sirven sin conexión; las imágenes necesitan red.
- **[DATO]** Borrar los datos del navegador, cambiar de navegador y, según el navegador, mover el archivo puede hacer que se pierdan las marcas guardadas.

## 4. Enfoques considerados

| Enfoque | A favor | En contra | Resultado |
|---|---|---|---|
| A. Un archivo HTML que se abre con doble clic | Nada que instalar | Las marcas viven solo en ese navegador | **Elegido por el usuario** |
| B. Web publicada | Funciona en el móvil | Necesita alojamiento; las marcas no se sincronizan | Descartado |
| C. Programa de escritorio | Ventana propia | Más trabajo sin ganancia real | Descartado |

## 5. Cómo funciona (decidido)

Todo este apartado es **[NUESTRO]** salvo donde se indica **[PEDIDO]**.

### 5.1 Datos y caché

- Se piden por rango y se guardan en `localStorage`, con claves que empiecen por `almanax-tracker:`.
- Si el año ya está guardado, se muestra sin esperar a la red. Un botón "Actualizar datos" los vuelve a pedir.
- Si una actualización falla, se conservan los datos anteriores.
- El almanax trae nombres anticuados de algunos objetos. El nombre (y el icono, si es otro) se toma por id de `/dofus3/v1/es/items/{resources|consumables|equipment}/all`, y solo se guardan los que hacen falta, en `almanax-tracker:names`. El calendario no espera a esas listas; si fallan, se queda el nombre que haya y se avisa.
- De esas listas sale también el tipo del objeto, que separa dos categorías de los recursos: Ganadería (Carburante de cercados 257, Mákina 249) y Runa (de forjamagia 133, de trascendencia 140, astral 197, Dracorruna 274, grabado de forjamagia 149). Sin la lista se queda la categoría del almanax.
- **[NUESTRO]** Si una actualización cambia el objeto o la cantidad de una fecha marcada como comprada, se quita esa marca y se muestra un aviso con las fechas afectadas.
- Los días sin datos se muestran como "sin datos todavía" y no se guardan como datos definitivos, para que una actualización posterior los rellene.
- El año 2027 termina en un tramo sin datos. Hay que comprobar qué responde un rango que cruza el final (puede ser 404 para todo el rango) y, si falla, pedir hasta el último día disponible o por meses. La fecha 2027-12-12 no debe quedar fija en el código como límite: la API puede publicar más días.
- Las fechas se manejan como texto `AAAA-MM-DD` en hora local del equipo. No usar `toISOString()` para obtener el día, porque puede desplazarlo.

### 5.2 Calendario

- Selector de año con 2026 y 2027. Navegación por meses. La semana empieza en lunes.
- Abre en el mes de hoy y destaca el día de hoy. Si hoy queda fuera de esos años, abre en el año disponible más cercano.
- Cada día muestra:
  - icono del objeto;
  - nombre del objeto, que se copia al hacer clic **[PEDIDO]**, con confirmación visible ("Copiado");
  - cantidad ya multiplicada por el número de personajes **[PEDIDO]**;
  - tipo **[PEDIDO]**: Equipable (`equipment`), Consumible (`consumables`), Recurso (`resources`) u "Otro" para cualquier otro valor;
  - casilla "Comprado" **[PEDIDO]**.
- La bonificación del día y los kamas de recompensa no se muestran en la primera versión. Nadie los pidió y ocupan sitio en la casilla.
- En pantallas estrechas, la rejilla de siete columnas pasa a una lista vertical de días.

### 5.3 Personajes

- Un número global, entero, mínimo 1, por defecto 1. Se recuerda entre sesiones.
- Un valor vacío o no válido no se aplica: se mantiene el último válido.
- Cambiarlo recalcula calendario y lista. No borra ninguna marca.
- Limitación conocida: un día marcado como comprado sigue marcado aunque después se suba el número de personajes. La aplicación no sabe cuántas unidades se compraron. Junto al campo se avisa en una línea.

### 5.4 Marcas de comprado

- Se guardan por fecha (`AAAA-MM-DD`), no por objeto. El mismo objeto en otro día es otra compra.
- **[NUESTRO]** Cada marca guarda la fecha, el `ankama_id` del objeto y la cantidad por personaje (sin multiplicar). Si una actualización de datos cambia el objeto o la cantidad de una fecha marcada, la marca se quita y el usuario ve un aviso con las fechas afectadas.
- Calendario y lista de compra leen las mismas marcas.
- **Exportar** descarga un archivo JSON con un número de versión del formato y, por cada marca, la fecha, el `ankama_id` y la cantidad por personaje.
- **Importar** sustituye las marcas actuales por las del archivo, tras una confirmación que diga cuántas hay ahora y cuántas trae el archivo. Un archivo no válido no cambia nada y muestra un error.
- Si el navegador no permite guardar, se avisa de forma visible y persistente.

### 5.5 Lista de compra

- Fechas "desde" y "hasta", ambas incluidas. Atajos: 7 días, 30 días y hasta fin de año (31 de diciembre del año actual). Los dos primeros cuentan hoy como primer día. Por defecto, 7 días.
- El rango puede cruzar de 2026 a 2027; se cargan los datos que falten.
- Suma el mismo objeto (`ankama_id`) entre días, multiplica por los personajes y excluye los días ya comprados.
- Cada fila muestra icono, nombre (se copia al hacer clic), tipo, cantidad total, número de días que suma y casilla.
- Marcar una fila marca como comprados los días pendientes que sumaba. La fila queda a la vista como hecha hasta que cambie el rango, para poder deshacer. Desmarcarla revierte solo las fechas que esa acción marcó.
- Si el rango incluye días sin datos, la lista lo dice e indica cuántos, para que no parezca completa.
- Si "desde" es posterior a "hasta", se muestra un aviso y no se calcula.

### 5.6 Estados

- **Cargando**: indicación visible en la zona que se está cargando.
- **Error**: mensaje en español que diga qué falló, con botón "Reintentar".
- **Vacío**: "No queda nada por comprar en estas fechas" y "sin datos todavía" son mensajes distintos.
- **Sin conexión**: con datos guardados la aplicación funciona; el icono que no cargue no debe descuadrar la casilla.

### 5.7 Copiar al portapapeles

Se copia solo el nombre del objeto, sin cantidad. Primero se usa la API del portapapeles; si no está disponible en `file://`, un método alternativo; si también falla, se deja el nombre seleccionado y se indica que se pulse Ctrl+C.

## 6. Boceto de la pantalla

**[NUESTRO]** Orientativo. Calendario y lista de compra son dos vistas de la misma página.

```
+----------------------------------------------------------------------+
| Almanax Tracker      Personajes: [ 1 ]        [Actualizar datos]     |
| [Calendario] [Lista de compra]                [Exportar] [Importar]  |
+----------------------------------------------------------------------+
| Año [2026 v]                 <  Diciembre  >                  [Hoy]  |
+---------+---------+---------+---------+---------+---------+----------+
| Lun     | Mar     | Mié     | Jue     | Vie     | Sáb     | Dom      |
+---------+---------+---------+---------+---------+---------+----------+
| 21      | 22      | 23      | 24      | 25      | 26 HOY  | 27       |
| [icono] | [icono] | [icono] | [icono] | [icono] | [icono] | [icono]  |
| Nombre  | Nombre  | Nombre  | Nombre  | Nombre  | Nombre  | Nombre   |
| x10     | x3      | x1      | x20     | x5      | x8      | x2       |
| Recurso | Consum. | Equip.  | Recurso | Recurso | Consum. | Recurso  |
| [x]     | [x]     | [ ]     | [ ]     | [ ]     | [ ]     | [ ]      |
+---------+---------+---------+---------+---------+---------+----------+

Vista "Lista de compra"

  Desde [2026-12-26]  Hasta [2027-01-01]   (7 días) (30 días) (Fin de año)

  [ ] [icono] Nombre del objeto    Recurso      x30   2 días
  [ ] [icono] Nombre del objeto    Consumible   x8    1 día
  [x] [icono] Nombre del objeto    Equipable    x1    1 día
```

Las abreviaturas "Consum." y "Equip." son solo del boceto; la aplicación muestra la palabra completa.

## 7. Dirección de diseño

**[PEDIDO]** Reglas antislop durante la construcción y auditoría al final.

**[NUESTRO]** Propuesta aprobada por el usuario:

> Design Read: "a personal daily-use tool for a Dofus player, sober utility style, dial ENERGY 1 / RHYTHM 1 / MOTION 1"

- Utilidad sobria: la información del día manda; sin decoración.
- Tema claro y oscuro según el sistema.
- Contraste WCAG AA en los dos temas.
- Todo se puede usar con teclado, con foco visible. El nombre que se copia es un botón real.
- Funciona a ancho de móvil.
- El estado "comprado" se distingue sin depender solo del color.

## 8. Cómo sabremos que está bien

**[NUESTRO]**

1. La lógica (sumar, multiplicar, excluir comprados, fechas del rango, deshacer) tiene pruebas automáticas, escritas antes que el código. Las pruebas ejecutan el mismo código que usa la aplicación, no una copia.
2. La aplicación se comprueba en un navegador real, abriendo el archivo con doble clic y haciendo clic en cada función: cargar, cambiar de mes y de año, copiar un nombre, marcar y desmarcar, cambiar personajes, usar la lista, exportar, importar, recargar la página y ver que todo sigue.
3. Se comprueban el error sin red, los dos temas, el uso con teclado y el ancho de móvil.
4. Auditoría antislop al final **[PEDIDO]**, con lo que encuentre corregido o explicado.

## 9. Lo que decide quien construya

- Organización interna del código dentro de `index.html`.
- Cómo ejecutar las pruebas sin dependencias externas. Node.js no está disponible en la terminal de este equipo a fecha de hoy, así que hay que resolverlo antes de empezar (por ejemplo, una página de pruebas que se abre en el navegador). Si hiciera falta instalar algo, se pregunta al usuario.
- Colores, tipografía del sistema, espaciado y textos exactos, dentro de la dirección de diseño.
- Forma de cambiar de vista y aspecto de la confirmación de copiado.
- Nombres de las claves de almacenamiento y formato interno de la caché.

## 10. Resumen de nuestras decisiones

1. Un solo `index.html` sin dependencias (la opción de archivo local la eligió el usuario; la forma técnica es nuestra).
2. Datos de la API de dofusdu.de en español, guardados en el navegador, con actualización manual.
3. Selector de año 2026 y 2027, abriendo en el mes actual.
4. Vista de calendario mensual, que en móvil pasa a lista.
5. Cuarto tipo "Otro" para valores desconocidos.
6. Un número global de personajes; las marcas no se borran al cambiarlo.
7. Lista de compra por rango de fechas, con atajos, suma por objeto y deshacer.
8. **[NUESTRO]** Marcas guardadas por fecha, cada una con `ankama_id` y cantidad por personaje; si una actualización de datos cambia el objeto o la cantidad, la marca se quita y se avisa de las fechas afectadas. Exportar incluye esos campos e importar sustituye.
9. Bonificación y kamas fuera de la primera versión.
10. Estilo sobrio 1/1/1, claro y oscuro, accesible (aprobado).
11. Pruebas automáticas de la lógica y comprobación manual en navegador.
12. Lo listado en no objetivos queda fuera.
