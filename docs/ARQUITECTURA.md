# Arquitectura de BrawlSmash

Este documento describe cómo está organizado el juego, cómo fluye un frame y
qué tocar para extenderlo sin romper el resto.

## Principios de diseño

- **Sin assets externos:** personajes, fondo, partículas y sonidos se generan
  en tiempo de ejecución. El repositorio se puede ejecutar recién clonado.
- **Lógica separada del render:** `player.py` contiene física/combate y también
  el renderer IK, pero el resto de sistemas (cámara, partículas, HUD) están
  desacoplados.
- **Tuning centralizado:** casi todos los números de balance viven en
  `game/constants.py` o en `ATTACK_LIBRARY` (`game/player.py`).
- **Un frame = una actualización:** no se usa `delta time`; el juego asume 60
  FPS (`FPS = 60`). Los timers están expresados en frames.

## Bucle principal

`main.py` define `App` (router de escenas) y `_GameScene` (partida).

```text
App.run()
  ├─ pygame.event.get()
  ├─ _dispatch(events)
  │   ├─ TitleScene    update + draw + handle_events
  │   ├─ SettingsScene update + draw + handle_events
  │   └─ _GameScene.tick(events, screen, fps)
  │        ├─ _handle_events()   (ESC, P, R, F1)
  │        ├─ _update(keys)      (solo si PLAYING)
  │        │   ├─ player.handle_input()
  │        │   ├─ _resolve_hits()
  │        │   ├─ player.update(platforms)
  │        │   ├─ match.update()
  │        │   ├─ particles.update()
  │        │   └─ camera.update(players)
  │        └─ _draw(screen, fps)
  │            ├─ stage.draw(world)
  │            ├─ particles.draw(world)
  │            ├─ players.draw(world)
  │            ├─ camera.apply(world, screen)
  │            └─ HUD + overlays (screen)
  └─ clock.tick(FPS)
```

### Escenas

`App._switch(scene)` guarda `settings.json` y construye una `_GameScene` nueva
cada vez que se entra a `"game"`. Las escenas se comunican devolviendo strings:
`"game"`, `"settings"`, `"title"`, `"quit"` o `""` (sin cambio).

## Módulos

| Módulo | Responsabilidad |
|---|---|
| `main.py` | `App`, router de escenas, `_GameScene`, combinación de sistemas. |
| `game/constants.py` | Dimensiones, colores, física, blast zones, stocks, versión. |
| `game/app_settings.py` | `AppSettings` (volumen, controles por defecto) y singleton `settings`. |
| `game/match.py` | Countdown, stocks, respawns, pausa y ganador. |
| `game/player.py` | Física, máquina de estados, ataques, hitlag, escudo, DI y render IK. |
| `game/hitbox.py` | `Hitbox` (golpe activo) y `Hurtbox` (volumen receptor). |
| `game/camera.py` | Zoom por dispersión de jugadores y screen shake. |
| `game/particle.py` | Chispas, polvo, shockwaves, números de daño y auras. |
| `game/sound.py` | Síntesis de SFX con `array` y `pygame.mixer`. |
| `game/stage.py` | `Platform` y fondo de ciudad nocturna pre-renderizado. |
| `game/scenes.py` | `TitleScene` y `SettingsScene`. |
| `game/ui.py` | HUD, stocks, combos, countdown, KO y overlays. |
| `game/widgets.py` | `Button` y `Slider` minimalistas. |

## Máquina de estados del jugador

```text
                 ┌──────────────┐
                 │    IDLE      │
                 └──┬───────┬───┘
        movimiento  │       │ salto / caída
                    ▼       ▼
              WALKING/RUNNING  AIRBORNE
                    │            │
       ataque       │            │ ataque aéreo
                    ▼            ▼
                ATTACKING   AIR_ATTACK
                    │            │
                    └────┬───────┘
                         │ golpe recibido
                         ▼
                      HITSTUN ──► (al terminar) IDLE/AIRBORNE
                         │
                         │ blast zone
                         ▼
                       DEAD ──► respawn ──► AIRBORNE

Estados especiales:
  SHIELDING   (escudo en suelo, se sale al soltar)
  AIR_DODGING (i-frames direccionales, termina en AIRBORNE)
```

`_update_state()` decide el estado pasivo (IDLE/WALKING/RUNNING/AIRBORNE),
mientras que los estados activos (ataque, hitstun, dodge, escudo) se controlan
con timers en `_update_combat()`.

### Input

`Player.handle_input(keys)` usa `pygame.key.get_pressed()` y detección de flanco
mediante `self._prev`:

- `just(k)` → recién pulsado.
- `released(k)` → recién soltado.
- Si `hitlag_frames > 0`, la entrada se procesa al terminar el hitlag (input
  buffering implícito).

## Datos de ataque

Cada ataque es un `AttackDef` inmutable:

```python
"heavy_f": AttackDef(
    name="heavy_f", startup=18, active=4, recovery=24,
    hb_offset_x=56, hb_offset_y=-4, hb_w=66, hb_h=50,
    damage=22.0, base_kb=17.0, kb_angle=36,
)
```

- `startup`: frames antes de que exista el hitbox.
- `active`: frames que dura el hitbox.
- `recovery`: frames de recuperación (cancelables por combo si aplica).
- `hb_offset_*`, `hb_w`, `hb_h`: posición/tamaño del hitbox relativo al jugador.
- `damage`, `base_kb`, `kb_angle`: datos de daño y knockback.
- `reverse_kb`: invierte la dirección horizontal (por ejemplo `bair`).
- `combo_follow` / `combo_window`: siguiente ataque y ventana para encadenar.

`_tick_attack()` crea el `Hitbox` en `startup + 1`, lo mantiene activo durante
`active` frames y lo elimina al terminar. El hitbox guarda `hit_targets` para no
golpear dos veces al mismo objetivo.

## Resolución de golpes

En `_GameScene._resolve_hits()`:

1. Se recorren los hitboxes activos del atacante.
2. Se compara `hitbox.get_rect()` con `defender.hurtbox.get_rect()`.
3. Si hay colisión y el defensor no está en `hit_targets`, se llama a
   `defender.receive_hit(hitbox, keys)`.
4. Si conecta:
   - se suma daño;
   - se calcula knockback;
   - se aplica DI;
   - se activa hitstun e hitlag en ambos;
   - se emiten SFX, partículas, shockwave, número de daño y screen shake.

### Knockback y DI

```text
kb = min(base_kb + damage × damage_percent × weight / 10, 55)
vx =  cos(angle) × kb × direction
vy = -sin(angle) × kb
```

El DI toma la dirección mantenida, calcula la diferencia angular con la
velocidad actual y rota como máximo `DI_MAX_ANGLE_DEG` (25°), escalando la
corrección al 35 % de la diferencia.

## Render

1. `Stage.draw()` pinta el fondo pre-renderizado y las plataformas.
2. `ParticleSystem.draw()` pinta efectos.
3. Cada `Player.draw()` dibuja:
   - escudo, si aplica;
   - personaje con solver IK de brazos y piernas;
   - líneas de velocidad en ataques pesados;
   - vignette roja en hitstun;
   - hurtbox/hitboxes si `F1` está activo.
4. `Camera.apply()` escala el buffer del mundo si hay zoom-out y aplica shake.
5. El HUD se dibuja sobre la pantalla final (no sufre zoom).
6. Overlays: countdown, FIGHT!, pausa y game over.

El mundo siempre se renderiza a 1280×720; al hacer zoom-out se escala la imagen
completa y se rellena con el color de fondo.

## Cámara

- Zoom objetivo según la caja que contiene a todos los jugadores vivos.
- `_ZOOM_START_SPREAD = 260 px`; a mayor separación, hasta `0.62`.
- Si queda un solo jugador vivo (respawn), vuelve suavemente a `1.0`.
- `shake(magnitude, frames)` acumula la sacudida y decae cada frame.

## Audio

`game/sound.py` sintetiza ondas seno, cuadradas y triangulares con envolvente
decaída y ruido opcional. No hay archivos de audio. Si el mixer no está
disponible, `SoundManager` queda en silencio y el juego sigue funcionando.

## Configuración

`AppSettings` es un singleton (`game.app_settings.settings`):

- `sfx_volume`: 0.0–1.0, se guarda en `settings.json`.
- `p1_controls` / `p2_controls`: mapas de acciones a `pygame.K_*`; hoy son
  valores por defecto en memoria (aún no hay editor de teclas).

El guardado es atómico (`settings.json.tmp` → `os.replace`) y tolerante a
errores: si el directorio es de solo lectura, `save()` devuelve `False` en vez
de lanzar una excepción.

## Cómo extender

### Añadir un ataque

1. Añade una entrada a `ATTACK_LIBRARY` en `game/player.py`.
2. Asígnala en `_select_attack()` según suelo/aire y dirección.
3. Si debe encadenar, define `combo_follow` y `combo_window`.
4. Añade un test en `tests/test_player.py`.

### Añadir un personaje

Hoy `_GameScene._build_entities()` crea dos jugadores con color, controles y
posición fijos. Para añadir un tercero o un selector de personajes:

1. Crea una estructura de datos de personaje (color, peso, stats).
2. Generaliza `_build_entities()` para iterar una lista de jugadores.
3. Ajusta el HUD (`HUD` asume dos paneles) y las posiciones de spawn.
4. Añade controles en `app_settings.py` y una tecla libre.

### Añadir un escenario

`Stage` define plataformas en `game/stage.py` y genera el fondo una vez. Para un
escenario nuevo:

1. Crea una función/clase de fondo pre-renderizado.
2. Define `Platform(...)` con las posiciones y tamaños.
3. Mantén las blast zones globales de `constants.py` o hazlas parte del stage.
4. Añade un test de humo que instancie el escenario.

### Añadir efectos

`ParticleSystem` expone emisores (`emit_hit_sparks`, `emit_landing_dust`,
`emit_shockwave`, `emit_damage_number`, `emit_shield_break`, etc.). Para un
efecto nuevo, añade un emisor y, si necesita una entidad propia, una clase con
`update()` y `draw()`.

## Rendimiento

- El fondo del stage se genera una vez y se cachea.
- Los sonidos se sintetizan una vez al arrancar.
- Las fuentes del HUD se cachean en `__init__`.
- El coste principal por frame son los `pygame.draw.*` del personaje IK y las
  partículas; con dos jugadores sobra margen para 60 FPS en hardware moderno.
- Si añades muchos jugadores o partículas, considera superficies cacheadas y
  límites de pool.

## Tests

La suite usa `pytest` y fuerza `SDL_VIDEODRIVER=dummy` / `SDL_AUDIODRIVER=dummy`.
`tests/conftest.py` inicializa pygame una vez por sesión. Los tests de lógica no
abren ventana; el smoke test crea una `App` completa y simula una partida.

```bash
pip install -r requirements-dev.txt
pytest
```

## Limitaciones conocidas

- Solo dos jugadores y un escenario.
- Sin gamepad, remapeo de teclas ni navegación de menús por teclado.
- Resolución fija 1280×720 y ventana no redimensionable.
- Sin música ni assets externos.
- Licencia MIT declarada en `LICENSE`.
