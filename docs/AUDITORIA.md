# Auditoría técnica de BrawlSmash

**Fecha:** 2026-12-04  
**Versión auditada:** 0.5 (commit `04d92e8`) → versión resultante: **0.6.0**  
**Entorno de verificación:** Windows, Python 3.13.14, pygame-ce 2.5.8, SDL 2.32.10  
**Alcance:** código completo (`main.py`, `game/`, empaquetado, repo, documentación
y tests).

## Resumen ejecutivo

El proyecto es un prototipo funcional y sorprendentemente completo para su
tamaño: combate, estados, cámara, partículas, HUD, audio procedural y build de
Windows ya estaban implementados. La auditoría encontró **un bug de gameplay
importante** (el short hop no funcionaba), varios problemas de robustez y una
ausencia total de tests, CI y documentación útil.

Estado tras la intervención:

- **31 tests** automatizados, todos pasando en modo headless.
- Correcciones de gameplay, cámara, audio, guardado y HUD.
- README completo, arquitectura, contribución, changelog y CI.
- Capturas de documentación generadas desde el propio juego.

## Metodología

1. Lectura completa de los 13 módulos y del script de empaquetado.
2. Ejecución real del juego en modo headless (`SDL_VIDEODRIVER=dummy`) con
   simulación de countdown, ataques, daño, KO y respawn.
3. Pruebas de estrés ligeras sobre el bucle de render y la persistencia.
4. Revisión estática de imports, código muerto, manejo de errores y estados.
5. Creación de una suite de regresión para los sistemas críticos.

> Limitación: no se hizo una partida manual con dos personas en una pantalla
> real. La verificación fue por simulación determinista y tests; conviene un
> playtest humano antes de publicar una release.

## Hallazgos y estado

| ID | Severidad | Área | Hallazgo | Estado |
|---|---|---|---|---|
| A-01 | **Alta** | Gameplay | El *short hop* nunca acortaba el salto: `min()` conservaba la velocidad del salto completo. | Corregido |
| A-02 | **Alta** | Proceso | Cero tests y cero CI: cualquier cambio de física o combate podía romper el juego sin aviso. | Corregido |
| A-03 | **Alta** | Documentación | README de 2 líneas; no explicaba instalación, controles ni build. | Corregido |
| A-04 | Media | UX | `FIGHT!` se mostraba durante ~1,17 s con los jugadores congelados; el control se desbloqueaba cuando el cartel desaparecía. | Corregido |
| A-05 | Media | Robustez | `SoundManager` podía lanzar excepción si no había dispositivo de audio. | Corregido |
| A-06 | Media | Rendimiento | El volumen se guardaba en disco en cada evento de movimiento del slider. | Corregido |
| A-07 | Media | Robustez | `AppSettings.save()` no manejaba `OSError` (directorio de solo lectura). | Corregido |
| A-08 | Media | Empaquetado | `settings.json` versionado y modificable por el usuario ensuciaba el repo. | Corregido |
| A-09 | Baja | UX | El countdown no sonaba en el “3” inicial. | Corregido |
| A-10 | Baja | Cámara | El zoom usaba `xs[-1] - xs[0]` y no reseteaba al morir un jugador. | Corregido |
| A-11 | Baja | HUD | Los stocks dibujados usaban `DEFAULT_STOCKS` en vez de `match.max_stocks`. | Corregido |
| A-12 | Baja | Memoria | El rematch tocaba listas privadas de partículas y no reseteaba cámara/timers. | Corregido |
| A-13 | Baja | Feedback | El emisor de partículas de *shield break* existía pero nunca se llamaba. | Corregido |
| A-14 | Baja | Mantenimiento | Docstrings de escenas describían un contrato de `update()` que no era el real; función `_center_x` duplicada. | Corregido |
| A-15 | Baja | Rendimiento | `_draw_fps` creaba una fuente nueva en cada frame. | Corregido |
| A-16 | Baja | Código | Imports de `PlayerState` dentro de bucles y `hasattr` repetidos. | Corregido |
| A-17 | **Alta** | Legal | El repo no tiene licencia. | **Abierto** |
| A-18 | Media | UX | Sin navegación de menús por teclado, gamepad ni remapeo de teclas. | **Abierto** |
| A-19 | Media | Producto | Resolución fija 1280×720, sin pantalla completa ni escalado configurable. | **Abierto** |
| A-20 | Baja | Producto | Un solo escenario y sin música. | **Abierto** |
| A-21 | Baja | CI/CD | No se publican releases con el `.exe`. | **Abierto** |
| A-22 | Baja | Tipado | Tipado parcial; no hay `mypy`/`ruff` configurados. | **Abierto** |

## Detalle de las correcciones principales

### A-01 · Short hop roto

En `game/player.py` la intención era cortar el salto al soltar pronto:

```python
self.vy = min(self.vy, JUMP_FORCE * SHORT_HOP_RATIO)
```

Como `JUMP_FORCE = -16.0` y el salto completo deja `vy = -16`, `min(-16, -9.28)`
devuelve `-16`: el salto seguía siendo completo. La corrección usa `max()`:

```python
self.vy = max(self.vy, JUMP_FORCE * SHORT_HOP_RATIO)
```

Ahora el salto corto deja `vy ≈ -9.28`. Hay un test de regresión que comprueba
que el salto corto es estrictamente más bajo que el completo.

### A-04 · FIGHT congelado

Antes, el estado seguía en `COUNTDOWN` durante las cuatro fases (incluida
`FIGHT!`), y la física solo se actualizaba en `PLAYING`. El resultado era un
cartel de más de un segundo con los jugadores bloqueados.

Ahora el countdown tiene **3 fases numéricas** (`3`, `2`, `1`). Al terminar:

- el estado pasa a `PLAYING`;
- se muestra un banner `FIGHT!` durante `FIGHT_BANNER_FRAMES = 40` frames;
- los jugadores ya pueden moverse mientras el banner se desvanece.

### A-05 · Audio opcional

`SoundManager` construye todos los sonidos dentro de un `try/except` y guarda
un diccionario vacío si el mixer falla. Todos los métodos usan `_play()` y no
hacen nada si no hay audio. Esto permite CI, servidores y máquinas sin tarjeta
de sonido.

### A-06/A-07 · Persistencia

- El slider ya no escribe en disco en cada `MOUSEMOTION`; `App._switch()` y
  `App._quit()` guardan una sola vez.
- `save()` escribe en `settings.json.tmp` y hace `os.replace()` atómico.
- Cualquier `OSError` se captura y se devuelve `False`.
- `load()` valida el JSON, el tipo y el rango 0.0–1.0.

### A-09/A-10/A-11 · Cámara, HUD y countdown

- El primer `update()` del countdown emite el beep del “3” mediante
  `_beeped_phase`.
- La cámara calcula la caja de todos los jugadores vivos y vuelve a `1.0`
  cuando queda uno solo. `Camera.reset()` limpia zoom y shake en el rematch.
- `HUD.draw(..., max_stocks=...)` dibuja tantos stocks como configure la partida.

### A-12/A-13 · Rematch y feedback

- `ParticleSystem.clear()` es API pública.
- `_rematch()` resetea partículas, cámara, flash de KO, combos, shake de
  porcentaje y timers de polvo.
- `Player.on_shield_break` permite que `_GameScene` emita la explosión de
  partículas del escudo roto.

## Verificación

```text
$ pytest
...............................                                          [100%]
31 passed in 0.88s
```

Comprobaciones adicionales:

- `python -m compileall main.py game tests tools` sin errores.
- Simulación headless de título, countdown, partida, ataque, daño, KO y respawn.
- Generación de `docs/img/title.png` y `docs/img/gameplay.png` a 1280×720.
- `python -m build` no se ejecutó; el empaquetado probado es PyInstaller.

## Recomendaciones abiertas (priorizadas)

1. **Añadir `LICENSE`.** Es la decisión legal más importante antes de aceptar
   contribuciones o distribuir binarios.
2. **Playtest humano.** Ajustar knockback, blast zones y ventanas de combo con
   dos jugadores reales. Los tests validan regresiones, no diversión.
3. **Soporte de gamepad y remapeo.** `settings` ya tiene mapas de controles;
   falta UI y persistencia.
4. **Pantalla completa y escalado.** Desacoplar la resolución lógica de la
   ventana o permitir `pygame.SCALED`/`FULLSCREEN`.
5. **Navegación de menús por teclado.** Hoy los botones dependen del ratón.
6. **CI de build.** Añadir un workflow que compile el `.exe` y lo adjunte a un
   release etiquetado.
7. **Calidad estática.** Configurar `ruff` y `mypy` en CI; empezar por
   `game/` y no bloquear el merge inicialmente.
8. **Más contenido.** Stages, personajes y música; el motor ya está preparado
   para ello, pero `_build_entities()` y `HUD` asumen dos jugadores.
9. **Perfilado.** Si se añaden más partículas o jugadores, medir con
   `pygame.time` / `cProfile` antes de optimizar.

## Conclusión

El núcleo del juego es sólido y legible. Con las correcciones aplicadas, tests y
documentación, el repositorio pasa de “prototipo que funciona en la máquina del
autor” a una base mantenible. Los riesgos restantes son principalmente de
producto (contenido, input, resolución) y legales (licencia), no de
arquitectura.
