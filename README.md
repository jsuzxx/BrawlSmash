# BrawlSmash

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![pygame-ce](https://img.shields.io/badge/pygame--ce-2.5%2B-2C7A3F)](https://pyga.me/)
[![Version](https://img.shields.io/badge/version-0.6.0-informational)](CHANGELOG.md)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Release](https://img.shields.io/github/v/release/jsuzxx/BrawlSmash?label=release)](https://github.com/jsuzxx/BrawlSmash/releases/latest)
[![CI](https://github.com/jsuzxx/BrawlSmash/actions/workflows/ci.yml/badge.svg)](https://github.com/jsuzxx/BrawlSmash/actions/workflows/ci.yml)

Juego de pelea 2D local para dos jugadores, inspirado en **Brawlhalla** y
**Super Smash Bros.** Todo el arte, el escenario y los efectos de sonido se
generan por código: el repositorio no necesita assets externos.

<p align="center">
  <img src="docs/img/gameplay.gif" alt="Gameplay de BrawlSmash: combate 1v1 con golpes, partículas y KO" width="640">
</p>

<p align="center"><em>Gameplay real grabado desde el juego. <a href="docs/video/gameplay.mp4">Ver el clip en MP4 (960×540)</a>.</em></p>

## Índice

- [Características](#características)
- [Requisitos](#requisitos)
- [Instalación rápida](#instalación-rápida)
- [Cómo jugar](#cómo-jugar)
- [Sistemas de combate](#sistemas-de-combate)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Desarrollo y tests](#desarrollo-y-tests)
- [Compilar un ejecutable](#compilar-un-ejecutable)
- [Configuración](#configuración)
- [Problemas comunes](#problemas-comunes)
- [Documentación](#documentación)
- [Roadmap](#roadmap)
- [Licencia](#licencia)

## Características

- **Combate local 1v1** con tres stocks por defecto y zonas de muerte (blast zones).
- **Sistema de porcentaje y knockback** que escala con el daño acumulado.
- **20 ataques** entre ligeros, pesados, aéreos, dash y combos encadenados.
- **Short hop, doble salto, fast-fall, platform-drop y air-dodge direccional**
  con frames de invencibilidad y *cooldown*.
- **Escudo con HP**, regeneración, *shield break* y aturdimiento.
- **DI (Directional Influence)**: al recibir un golpe puedes desviar la
  trayectoria hasta ±25°.
- **Hitlag, screen shake, partículas, shockwaves, números de daño y anunciador KO**.
- **Cámara dinámica** que hace zoom-out cuando los jugadores se separan.
- **Escenario de ciudad nocturna** generado proceduralmente con 4 plataformas.
- **Audio procedural** (sin archivos `.wav`/`.ogg`) y volumen persistente.
- **Menú de título y pantalla de ajustes** con `pygame-ce`.
- **Tests automáticos y CI** para evitar regresiones.

## Requisitos

| Requisito | Versión |
|---|---|
| Python | 3.10 o superior (probado con 3.13) |
| pygame-ce | 2.5.0 o superior |
| Sistema | Windows, Linux o macOS |
| Entrada | Teclado (dos jugadores en el mismo teclado) |

> **Nota:** el proyecto usa `pygame-ce` (Community Edition), no el paquete
> `pygame` clásico. Instala `pygame-ce` y desinstala `pygame` si ambos están
> presentes para evitar conflictos.

## Instalación rápida

```bash
git clone https://github.com/jsuzxx/BrawlSmash.git
cd BrawlSmash
```

### Windows (PowerShell / CMD)

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

### Instalación como paquete (opcional)

```bash
pip install -e .
brawlsmash
```

Esto instala el comando `brawlsmash` y las dependencias declaradas en
`pyproject.toml`.

## Cómo jugar

![Pantalla de título](docs/img/title.png)

Desde el menú principal puedes usar **ENTER** para jugar, hacer clic en los
botones o pulsar **ESC** para salir.

### Controles

| Acción | Jugador 1 | Jugador 2 |
|---|---|---|
| Moverse | `A` / `D` | `←` / `→` |
| Saltar | `W` | `↑` |
| Ataque ligero | `G` | `K` |
| Ataque pesado | `H` | `L` |
| Escudo (en suelo) | `F` (mantener) | `J` (mantener) |
| Air-dodge (en aire) | `F` | `J` |
| Fast-fall (en aire) | `S` | `↓` |
| Bajar de plataforma | `S` | `↓` |
| DI (al recibir golpe) | Cualquier dirección | Cualquier dirección |

| Acción global | Tecla |
|---|---|
| Pausa | `P` |
| Rematch (pantalla de fin) | `R` |
| Volver al menú | `ESC` |
| Overlay de debug / FPS / hurtboxes | `F1` |

### Reglas básicas

1. Cada jugador empieza con **3 stocks**.
2. Los golpes aumentan el porcentaje de daño del rival.
3. Cuanto más porcentaje tenga un jugador, más lejos sale despedido.
4. Si un jugador cruza una **blast zone**, pierde un stock y reaparece tras
   ~1,5 segundos con invencibilidad temporal.
5. Gana el último jugador con stocks.

La partida empieza con un conteo **3 · 2 · 1 · FIGHT!**. Los jugadores ya tienen
control cuando aparece `FIGHT!`.

### Direcciones de ataque

Los ataques se eligen según la dirección mantenida y si estás en suelo o aire:

| Situación | Ligero | Pesado |
|---|---|---|
| Suelo, sin dirección | `jab1` (combo de 3 golpes) | `heavy_n` |
| Suelo, adelante | `ftilt` | `heavy_f` |
| Suelo, arriba | `utilt` | `heavy_u` |
| Suelo, abajo | `dtilt` | `heavy_d` |
| Corriendo | `dash_l` | `dash_h` |
| Aire, sin dirección | `nair` | `fair_h` |
| Aire, adelante | `fair` | `fair_h` |
| Aire, atrás | `bair` | `fair_h` |
| Aire, arriba | `uair` | `uair_h` |
| Aire, abajo | `dair_l` | `dair_h` |

Algunos ataques tienen **combo follow-up**: durante la recuperación, pulsa el
ataque ligero para encadenar (`jab1 → jab2 → jab3`, `ftilt → utilt`,
`dash_l → uair`, `nair → fair`).

## Sistemas de combate

### Porcentaje y knockback

El daño acumulado se muestra como porcentaje. La fórmula base es:

```text
knockback = min(base_kb + (damage × damage_percent × weight) / 10, 55)
```

Por eso un ataque débil a 150 % puede mandar lejos, mientras que a 0 % apenas
mueve al rival. El HUD cambia de color al acercarse a porcentajes peligrosos.

### Short hop

Pulsa salto y suéltalo en los primeros **5 frames** para hacer un salto corto.
Si mantienes la tecla, haces un salto completo. También hay doble salto.

### Escudo y air-dodge

- En el suelo, mantén escudo para bloquear. El escudo pierde HP mientras se
  mantiene y se regenera al soltarlo.
- Si el escudo llega a 0, se rompe: el jugador sale volando y queda aturdido.
- En el aire, pulsa escudo para hacer un **air-dodge** en la dirección que
  estés manteniendo (8 direcciones). Tiene *i-frames* y un *cooldown* que se
  reinicia al tocar suelo.

### DI (Directional Influence)

Mientras vuelas por un golpe, mantén una dirección para desviar tu trayectoria
hasta 25°. Se nota especialmente en golpes fuertes cerca del borde.

### Hitlag y screen shake

Los golpes congelan brevemente a atacante y defensor (hitlag) y sacuden la
cámara. El hitlag escala con el daño, hasta un máximo de 6 frames.

![Golpe pesado con chispas, shockwave y número de daño](docs/img/gameplay.png)

## Estructura del proyecto

```text
BrawlSmash/
├─ main.py                  # Punto de entrada, App y escena de juego
├─ game/
│  ├─ __init__.py           # Versión del paquete
│  ├─ constants.py          # Pantalla, colores, física y tuning
│  ├─ app_settings.py       # settings.json, volumen y controles por defecto
│  ├─ match.py              # Stocks, respawn, countdown y condición de victoria
│  ├─ player.py             # Física, estados, ataques y render IK
│  ├─ hitbox.py             # Hitbox y hurtbox
│  ├─ camera.py             # Zoom dinámico y screen shake
│  ├─ particle.py           # Partículas, shockwaves y números flotantes
│  ├─ sound.py              # SFX sintetizados proceduralmente
│  ├─ stage.py              # Plataformas y fondo de ciudad nocturna
│  ├─ scenes.py             # Título y ajustes
│  ├─ ui.py                 # HUD, combos, countdown y overlays
│  └─ widgets.py            # Botones y slider
├─ tests/                   # Suite de pytest (headless)
├─ docs/
│  ├─ ARQUITECTURA.md       # Diseño técnico y guía de extensión
│  ├─ AUDITORIA.md          # Hallazgos de la auditoría y estado
│  ├─ img/                  # Capturas y GIF de gameplay
│  └─ video/                # Clip MP4 de gameplay
├─ tools/
│  ├─ capture_screenshots.py
│  └─ record_gameplay.py    # Graba el clip de gameplay (bots + ffmpeg)
├─ BrawlSmash.spec          # Configuración de PyInstaller
├─ build.bat                # Build de Windows
├─ pyproject.toml           # Metadatos, entry point y pytest
├─ requirements.txt
├─ requirements-dev.txt
├─ settings.example.json
├─ LICENSE                  # Licencia MIT
└─ CHANGELOG.md
```

## Desarrollo y tests

```bash
pip install -r requirements-dev.txt
pytest
```

La suite usa los drivers *dummy* de SDL, así que funciona sin pantalla ni
tarjeta de sonido (útil para CI). Cubre, entre otras cosas:

- countdown, beeps, pausa, stocks, respawn y condición de victoria;
- short hop, selección de ataques, daño, knockback, escudo, air-dodge y DI;
- zoom/reset de cámara;
- partículas y persistencia de ajustes;
- smoke test completo: arrancar la app, iniciar partida y conectar un golpe.

También puedes regenerar las capturas de documentación:

```bash
python tools/capture_screenshots.py
```

Y el clip de gameplay (necesita `imageio-ffmpeg` para codificar el vídeo y el
GIF; los bots juegan una partida real):

```bash
pip install imageio-ffmpeg
python tools/record_gameplay.py
```

Escribe `docs/img/gameplay.gif` y `docs/video/gameplay.mp4`. Con
`--stats-only` simula la partida sin generar archivos, y con `--seed` /
`--seconds` puedes probar otras tomas.

### Estilo

- Python 4 espacios, UTF-8 y saltos de línea LF (ver `.editorconfig`).
- Mantén el tuning de gameplay en `game/constants.py` y las definiciones de
  ataques en `ATTACK_LIBRARY` (`game/player.py`).
- Añade un test cuando cambies física, combate o estados de partida.

## Compilar un ejecutable

En Windows, con Python y PyInstaller disponibles:

```bat
build.bat
```

O manualmente:

```bash
python -m pip install pyinstaller
python -m PyInstaller BrawlSmash.spec --clean --noconfirm
```

El ejecutable queda en `dist\BrawlSmash.exe`. Es un build *windowed* (sin
consola). Al no estar firmado, Windows SmartScreen o algunos antivirus pueden
mostrar una advertencia la primera vez.

También puedes descargar el binario ya compilado desde la página de
[Releases](https://github.com/jsuzxx/BrawlSmash/releases). El workflow
`.github/workflows/release.yml` compila y publica el `.exe` automáticamente
cuando se empuja un tag `v*`.

## Configuración

- El juego lee y escribe `settings.json` en el directorio de trabajo.
- `settings.example.json` es la plantilla versionada; `settings.json` está en
  `.gitignore` para no ensuciar el repositorio con preferencias locales.
- El único ajuste persistente por ahora es `sfx_volume` (0.0–1.0). Los controles
  por defecto viven en `game/app_settings.py`.
- Si el directorio es de solo lectura, el guardado falla de forma silenciosa y
  el juego sigue funcionando con los valores por defecto.

## Problemas comunes

| Problema | Solución |
|---|---|
| `ModuleNotFoundError: pygame` | Activa el entorno virtual e instala `pip install -r requirements.txt`. |
| `pygame.error` al iniciar audio | El juego debería arrancar en silencio; revisa que `pygame-ce` esté actualizado. |
| No se guarda el volumen | Ejecuta el juego desde una carpeta con permisos de escritura. |
| El ejecutable no abre | Compila de nuevo y revisa la consola de PyInstaller; prueba `python main.py` primero. |
| SmartScreen bloquea el `.exe` | Es normal en binarios sin firma; usa "Más información → Ejecutar de todas formas" o ejecuta desde Python. |
| El short hop no sale | Suelta salto en los primeros 5 frames; no lo mantengas. |
| Va lento | Cierra otras apps, actualiza drivers y prueba a 1280×720; el juego apunta a 60 FPS. |

## Documentación

- [Arquitectura y guía de extensión](docs/ARQUITECTURA.md): cómo funciona el
  bucle, la máquina de estados y cómo añadir ataques, personajes o escenarios.
- [Auditoría técnica](docs/AUDITORIA.md): bugs encontrados, severidad, estado y
  recomendaciones pendientes.
- [Contribuir](CONTRIBUTING.md): flujo de trabajo, tests y checklist de PR.
- [Changelog](CHANGELOG.md): historial de versiones.

## Roadmap

- [ ] Soporte de gamepad y remapeo de teclas desde la UI.
- [ ] Navegación completa de menús con teclado.
- [ ] Pantalla completa y resolución configurable.
- [ ] Más personajes, stages y música.
- [ ] IA básica para un modo de un jugador.
- [ ] Replays y modo entrenamiento con hitboxes visibles.
- [x] Releases automáticas con binarios en cada tag.

## Licencia

Este proyecto se distribuye bajo la licencia **MIT**. Consulta
[`LICENSE`](LICENSE) para el texto completo. En resumen: puedes usar, copiar,
modificar, fusionar, publicar, distribuir, sublicenciar y vender copias del
software, siempre que incluyas el aviso de copyright y la licencia. El software
se entrega **sin garantías**.

---

Hecho con Python y `pygame-ce`. Si te sirve, deja una estrella en el repo.
