# Estado y rumbo del proyecto

Una evaluación de hacia dónde va xpire, escrita al cerrar la fase del reloj
(diciembre de 2026), para guiar las siguientes decisiones. Complementa al
[plan de atención de issues](PLAN_DE_ATENCION.md), que ordenó el trabajo
anterior.

## Hacia dónde va

xpire está pasando de ser *un emulador que corre juegos* a ser *un modelo de
la placa que se puede estudiar*: cada parte del hardware original tiene su
equivalente en el código, con el mismo nombre, el mismo comportamiento y una
referencia a dónde está documentado. Eso es lo más valioso del proyecto, y lo
que deben cuidar las decisiones que siguen.

## Lo que funciona bien

### La fidelidad es un objetivo concreto y verificable

"Lo más fiel posible" no se queda en intención:

- Cada cambio al hardware se basa en el driver de MAME
  (`src/mame/midw8080/mw8080bw.cpp`) y en la documentación de la placa.
- Cada fase se verifica con trazas de 3000 cuadros, con las mismas entradas,
  en los juegos soportados. Si algo cambia, se explica antes de aceptarlo:
  al mantener la línea INT hasta que el CPU la acepta, la RAM de los juegos
  cambió, y se comprobó que restaurando solo el comportamiento anterior
  volvía a coincidir exactamente.

### La arquitectura se parece cada vez más a la placa

| En la placa | En xpire |
|---|---|
| El CPU no ve la memoria: la ve a través de un bus que decodifica direcciones | `MemoryBus`, con `RAM`, `ROM` y los espejos de MAME |
| Un oscilador de 19.968 MHz dividido por contadores | `Oscillator`, `ClockDivider` |
| Las cadenas de conteo horizontal y vertical | `CounterChain`, `SyncChain`, vivas sobre el planificador |
| El flip-flop E3 que mantiene la línea INT | `InterruptFlipFlop` |
| Todo ocurre en el tiempo del reloj maestro | `Scheduler`, una línea de tiempo en ticks del oscilador |

Así el código sirve para aprender cómo funciona la máquina, no solo para
jugar.

### La forma de trabajar es sólida

- PRs pequeños y encadenados hacia una rama de integración por fase.
- Pruebas al 100 % de cobertura en lo que cambia.
- Documentación que explica el porqué, no solo el qué
  (`docs/games/space-invaders-board.md`).
- Revisión visual de lo que se ve en pantalla: el centrado del juego, el
  ancho de las franjas del borde y la legibilidad de las scanlines se
  corrigieron así; las pruebas no los habrían detectado.

## Lo que hay que vigilar

### La escena acumula responsabilidades

`xpire/scenes/space_invaders.py` mezcla dos cosas distintas:

- **La placa:** el mapa de memoria, los relojes, las cadenas de conteo, las
  interrupciones, el puerto de sonido y la memoria de video.
- **La presentación:** el lienzo con la proporción de la pantalla, el borde
  de colores, el marco y el dibujo de cada línea en él (PR #110).

Las scanlines (PR #111) quedaron en `xpire/engine.py`, así que la
presentación ya vive en dos lugares. Con el PR #111 la escena tiene 429
líneas y 20 métodos. Cuanto más crezca así, más difícil será probar y
cambiar cada parte sin tocar la otra.

### El rendimiento baja con cada paso de fidelidad

Space Invaders, con `scripts/benchmark.py`:

| Momento | fps |
|---|---|
| Antes del bus de memoria | ~468 |
| Con el planificador y la placa por eventos | ~391 |
| Con el borde (PR #110) | ~386 |

Sobra margen para los 59.54 cuadros por segundo de la placa, pero cada
mejora cuesta. Si algún día el video se emula a nivel de byte, o se agrega
una máquina más exigente, el costo de hacerlo en Python va a pesar.

### Fidelidad y adornos deben quedar separados

El borde de colores, el marco y las scanlines no existen en la placa. Está
bien tenerlos como opciones, siempre que:

- nunca afecten la emulación (el CPU, la memoria, los tiempos);
- las capturas de `docs/screenshots` y las trazas de verificación sigan
  sin ellos, como hoy.

## Siguientes pasos

### 1. Separar la placa de la presentación

Antes de agregar más efectos:

- **Placa:** solo el hardware emulado. Como salida, cada línea de video
  en el momento en que el haz la recorre.
- **Presentación:** recibe esas líneas y decide cómo mostrarlas: el lienzo
  con la proporción de la ventana, el borde, el marco, las scanlines y la
  rotación del monitor. Reúne lo que hoy está repartido entre la escena y
  el engine.

Las trazas de verificación deben dar exactamente el mismo resultado antes
y después, porque es un cambio de lugar, no de comportamiento.

### 2. Completar la placa

- **Watchdog:** la placa reinicia el CPU si el programa no escribe en el
  puerto 6 durante 255 cuadros. No está emulado; sería un temporizador del
  planificador.
- **Sonido:** hoy cada efecto empieza en cuanto el CPU escribe en el puerto,
  pero el CPU corre un cuadro completo de golpe y luego espera, así que un
  sonido puede adelantarse hasta un cuadro (unos 17 ms) respecto al momento
  de la placa. Los efectos son muestras grabadas, no los circuitos
  analógicos. Revisar si conviene programar los sonidos en el tiempo del
  planificador.

### 3. Comparar con una referencia externa

Hoy las trazas comparan xpire consigo mismo: detectan cambios, no errores.
Comparar automáticamente contra MAME (por ejemplo, el estado de la RAM o los
cuadros en momentos fijos, con las mismas entradas) daría a "fiel" una
referencia externa.
