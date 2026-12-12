# Plan de atención de issues

Este plan ordena los issues abiertos a partir del análisis preliminar del repositorio (#43–#62). Cada fase entrega valor por sí misma y prepara la siguiente.

## Principios

1. **Primero la red de seguridad.** Hoy los tests pasan, pero no detectan ninguno de los bugs de CPU reportados. Antes de cambiar la semántica de las instrucciones necesitamos una forma objetiva de verificarla.
2. **PRs pequeños y temáticos.** Cada PR resuelve uno o varios issues relacionados, incluye tests que fallan antes del fix y cierra los issues con `Closes #N`.
3. **Corregir y luego refactorizar.** Los cambios de arquitectura (#59) y limpieza (#58) van después de los fixes funcionales, para no mezclar cambios de comportamiento con movimientos de código.

## Resumen por fases

| Fase | Objetivo | Issues | Prioridad |
|---|---|---|---|
| 0 | CI confiable y red de seguridad | #60, #61 | Alta |
| 1 | Flujo de control correcto | #43, #44, #45, #51, #52 | Crítica |
| 2 | Aritmética y flags correctos | #46, #47, #48, #49, #53 | Alta |
| 3 | Temporización y hardware de Space Invaders | #50, #54, #55 | Media |
| 4 | Empaquetado y CLI | #56, #57 | Media |
| 5 | Deuda técnica, arquitectura y rendimiento | #58, #59, #62 | Baja |

```
Fase 0 ──► Fase 1 ──► Fase 2 ──► Fase 3
   │                              │
   └──────► Fase 4 (en paralelo)  └──► Fase 5
```

La Fase 4 no depende de la CPU y puede avanzar en paralelo con las Fases 1–3.

---

## Fase 0: CI confiable y red de seguridad

**Objetivo:** que cada PR posterior se valide automáticamente contra el comportamiento real del 8080.

| PR | Issues | Alcance |
|---|---|---|
| 0.1 | #60 | Unificar `test.yml` y `coverage.yml` (`on: [push, pull_request]`), actualizar a `actions/checkout@v4` y `actions/setup-python@v5`, agregar un paso de lint (`black --check`, `isort --check`, `pyflakes`), probar en una matriz de Python 3.9–3.13 y alinear el `Makefile` con CI. |
| 0.2 | #61 | Agregar un harness mínimo de CP/M (BDOS `CALL 5`, funciones 2 y 9) y tests de integración con ROMs de diagnóstico (TST8080, 8080PRE y CPUTEST; 8080EXM como test lento opcional). Agregar un test que compruebe que los 256 opcodes están registrados. |

**Criterio de salida:** el CI corre en cada PR. Los tests de ROMs de diagnóstico existen y se marcan como `expectedFailure` hasta que se corrijan las fases 1 y 2.

> Nota: verificar la licencia de las ROMs antes de incluirlas en el repo. Si no se pueden redistribuir, descargarlas en CI.

---

## Fase 1: Flujo de control (crítico)

**Objetivo:** que los programas sigan la ruta de ejecución correcta. Estos bugs hacen que el código tome saltos equivocados o se detenga con una excepción.

| PR | Issues | Alcance |
|---|---|---|
| 1.1 | #43, #51 | Usar un único handler `rst(n)` para 0xC7–0xFF que se ejecute siempre. Mover la comprobación de `interrupts_enabled` a `execute_interrupt`, que además debe limpiar `halted`. Hacer que `HLT` sume 7 ciclos y que `execute_instruction` respete `halted`, sumando 4 ciclos por paso para evitar un bucle infinito en la escena. Ajustar `SpaceInvadersScene.handle_interrupts`. |
| 1.2 | #44, #45 | Corregir la condición de `JPO` y `RP`. |
| 1.3 | #52 | Registrar los aliases no documentados (NOP, `JMP` 0xCB, `RET` 0xD9, `CALL` 0xDD/0xED/0xFD) y crear una excepción `UnknownOpcode`. |

**Tests requeridos:** un caso por instrucción y condición (salto tomado y no tomado), `RST` con interrupciones deshabilitadas, `HLT` seguido de una interrupción, y la cobertura de los 256 opcodes.

**Criterio de salida:** 8080PRE pasa y Space Invaders sigue arrancando y jugándose (prueba manual).

---

## Fase 2: Aritmética y flags

**Objetivo:** flags correctos en todas las operaciones de la ALU.

La mayoría de estos bugs vienen de calcular los flags con fórmulas distintas en cada instrucción. La solución recomendada es **centralizar la lógica de la ALU** en pocos helpers y que todas las instrucciones los usen:

```python
def _add8(self, a, b, carry=0) -> int   # ADD, ADC, ADI, ACI, INR
def _sub8(self, a, b, borrow=0) -> int  # SUB, SBB, SUI, SBI, CMP, CPI, DCR
def _logic_flags(self, result, ac)      # ANA, ANI, ORA, ORI, XRA, XRI
```

| PR | Issues | Alcance |
|---|---|---|
| 2.1 | #49 | Crear `_add8` y migrar a él ADD, ADC, ADI y ACI (el carry anterior se captura antes de modificar los flags). |
| 2.2 | #47, #46 | Crear `_sub8` y migrar a él SUB, SBB, SUI, SBI, CMP, CPI y el acarreo auxiliar de DCR/INR. |
| 2.3 | #48 | Reescribir `DAA` y ampliar `test_daa.py` con los casos límite (0x9A, carry previo). |
| 2.4 | #53 | `POP PSW` limpia los bits 3 y 5, acarreo auxiliar correcto en ANA/ANI/ORA/ORI/XRA, el PC vuelve a 0 al pasar de `0xFFFF`, y eliminar `self.flags = {}`. |

**Tests requeridos:** tablas exhaustivas o aleatorias que comparen contra un modelo de referencia, por ejemplo usando Faker, que ya está en las dependencias.

**Criterio de salida:** TST8080 y CPUTEST pasan, y 8080EXM pasa o tiene sus fallas documentadas.

---

## Fase 3: Temporización y hardware

| PR | Issues | Alcance |
|---|---|---|
| 3.1 | #50 | Corregir los ciclos indicados en el issue y agregar un test parametrizado opcode → ciclos contra una tabla de referencia. |
| 3.2 | #54 | `P1Controls.reset()` deja el bit 3 en 1, y `_value` pasa a ser atributo de instancia. |
| 3.3 | #55 | Corregir `load_rom` (`> 0x10000`) y evaluar una abstracción de memoria por máquina (ROM de solo lectura y espejo de RAM). Revisar la dirección que usa `XpireScene` para el color de fondo. |

**Criterio de salida:** Space Invaders corre con la temporización y los controles correctos (verificación manual del modo attract y del juego).

---

## Fase 4: Empaquetado y CLI (en paralelo)

| PR | Issues | Alcance |
|---|---|---|
| 4.1 | #56 | Mover `space_invaders.ttf` a `xpire/assets/` y cargarla con `importlib.resources`. Mover el CLI a `xpire/cli.py` y migrar a `pyproject.toml` con `python_requires` y dependencias mínimas. Separar `requirements-dev.txt`. Ejecutar los tests en `python-publish.yml` antes de publicar. |
| 4.2 | #57 | Implementar `xpire machines` o quitar la referencia, y mostrar los errores esperados con `click.ClickException`. |

**Criterio de salida:** `pip install .` en un entorno limpio y `xpire run <rom>` funcionan fuera del directorio del repo.

---

## Fase 5: Deuda técnica, arquitectura y rendimiento

| PR | Issues | Alcance |
|---|---|---|
| 5.1 | #58 | Eliminar el código muerto (`machine.py`, `screen.py`, `register.py`, `services.py`, constantes sin uso) junto con sus tests, y corregir los errores de escritura en nombres (`Addresss`, `COLOR_PALETE`, etc.). |
| 5.2 | #59 | Crear una tabla de instrucciones por clase de CPU (`__init_subclass__`), convertir `AbstractCPU` en `ABC` con la interfaz real y usar excepciones de dominio. Cambiar el nombre de `exceptions.BaseException`. |
| 5.3 | #62 | Perfilar con `cProfile`, renderizar el framebuffer en bloque (`surfarray`) y cachear la fuente. Medir los FPS antes y después. |

**Criterio de salida:** la cobertura no baja, el rendimiento medido es igual o mejor, y agregar una segunda CPU no requiere tocar `InstructionManager`.

---

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Corregir los flags rompe Space Invaders, que podría depender por casualidad de un comportamiento incorrecto. | Probar manualmente al cerrar cada fase y validar contra las ROMs de diagnóstico, no contra el juego. |
| Las ROMs de diagnóstico tienen licencias poco claras. | Descargarlas en CI en lugar de incluirlas en el repo. |
| El refactor de la ALU (Fase 2) introduce regresiones. | Escribir primero los tests de comparación contra el modelo de referencia y migrar una familia de instrucciones por PR. |
| 8080EXM es lento en Python puro (puede tardar horas). | Marcarlo como test lento y ejecutarlo solo en un workflow manual o nocturno. |

## Seguimiento

- Crear un milestone por fase (`Fase 0` … `Fase 5`) y asignarle sus issues.
- Cada PR enlaza sus issues con `Closes #N`.
- Actualizar este documento al cerrar cada fase.
