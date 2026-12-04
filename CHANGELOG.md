# Changelog

Todos los cambios relevantes de este proyecto se documentan aquí.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y el versionado pretende seguir [Semantic Versioning](https://semver.org/lang/es/).

## [Unreleased]

### Añadido

- Clip de gameplay en el README (`docs/img/gameplay.gif`) y versión MP4 en
  `docs/video/gameplay.mp4`, grabados desde el propio juego.
- `tools/record_gameplay.py`: bots headless que juegan una partida real y
  exportan el clip con `ffmpeg` (`imageio-ffmpeg`), con modos `--stats-only`,
  `--seed`, `--seconds` y volcado de frames para depurar.

## [0.6.0] — 2026-12-04

Auditoría técnica, corrección de bugs y base de mantenimiento.

### Añadido

- Suite de **31 tests** con `pytest` y soporte headless (SDL dummy).
- Workflow de CI para Linux y Windows (Python 3.10 y 3.13).
- `pyproject.toml` con metadatos, entry point `brawlsmash` y configuración de
  pytest.
- `requirements-dev.txt`, `.editorconfig` y `settings.example.json`.
- README completo en español: instalación, controles, mecánicas, build,
  troubleshooting y roadmap.
- Documentación de arquitectura (`docs/ARQUITECTURA.md`) y auditoría
  (`docs/AUDITORIA.md`).
- `CONTRIBUTING.md` y este `CHANGELOG.md`.
- Licencia MIT (`LICENSE`).
- Workflow de release: al empujar un tag `v*` se compila el `.exe` en Windows,
  se ejecutan los tests y se publica el binario en GitHub Releases.
- Capturas de título y gameplay generadas desde el propio juego.
- `tools/capture_screenshots.py` para regenerarlas.
- Callback `Player.on_shield_break` y partículas de rotura de escudo.
- `ParticleSystem.clear()` y `Camera.reset()` como API pública.
- Banner `FIGHT!` mientras los jugadores ya tienen control.

### Corregido

- **Short hop**: el salto corto no acortaba la altura por usar `min()` en vez de
  `max()` al recortar `vy`.
- Countdown: el “3” inicial no sonaba.
- `FIGHT!` congelaba la partida durante más de un segundo.
- `SoundManager` fallaba si no había dispositivo de audio.
- `AppSettings.save()` lanzaba excepción en directorios de solo lectura.
- El volumen se escribía en disco en cada movimiento del slider.
- `settings.json` versionado ensuciaba el repositorio.
- La cámara no reseteaba el zoom al quedar un solo jugador vivo.
- El HUD usaba `DEFAULT_STOCKS` en vez de `match.max_stocks`.
- El rematch no limpiaba cámara, flash de KO ni timers.
- `_draw_fps` creaba una fuente por frame.
- Imports redundantes dentro de bucles y código duplicado en `scenes.py`.

### Cambiado

- `main()` como entry point reutilizable.
- `GameScene._rematch()` usa APIs públicas de cámara/partículas.
- `HUD.draw()` acepta `max_stocks`.
- `SoundManager` usa un diccionario interno y degrada a silencio.
- `build.bat` comprueba Python/PyInstaller y usa `--noconfirm`.
- `.gitignore` cubre caches de test, cobertura y `settings.json`.

## [0.5.0] — anterior

### Añadido

- Personajes animados con solver IK de brazos y piernas.
- Efectos avanzados: hit sparks, shockwaves, números de daño, polvo, auras.
- Countdown 3-2-1-FIGHT y anunciador de KO.
- Pantalla de título y ajustes con slider de volumen.
- Audio procedural y build de PyInstaller.

### Corregido

- Orden de argumentos en `pygame.draw.line` del brazo delantero.

## [0.4.0] — anterior

### Añadido

- Mecánicas competitivas: escudo, air-dodge, DI, hitlag, fast-fall.
- Zoom dinámico y HUD rediseñado.
- Escenario de ciudad nocturna.

## [0.3.0] — anterior

### Añadido

- Sistema de escenas.
- Ataques ligeros y pesados.
- Motor de combos.
- Corrección del bucle de sonido.

## [0.2.0] — anterior

### Añadido

- Sistemas de combate, partículas y estado de partida.

## [0.1.0] — inicial

### Añadido

- Motor base de BrawlSmash.
