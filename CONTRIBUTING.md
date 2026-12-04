# Contribuir a BrawlSmash

¡Gracias por querer aportar! Este es un proyecto pequeño de juego 2D con
`pygame-ce`. La idea es mantenerlo simple, legible y con regresiones cubiertas
por tests.

## Antes de empezar

- Busca si ya existe un issue o PR relacionado.
- Para cambios grandes (nuevo personaje, red de juego, refactor del motor),
  abre primero un issue para acordar el enfoque.
- No hace falta experiencia previa en motores de juego; el código está pensado
  para leerse.

## Preparar el entorno

```bash
git clone https://github.com/jsuzxx/BrawlSmash.git
cd BrawlSmash
python -m venv .venv
```

Windows:

```bat
.venv\Scripts\activate
```

Linux/macOS:

```bash
source .venv/bin/activate
```

Instala dependencias de desarrollo:

```bash
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

## Ejecutar y probar

```bash
python main.py          # jugar
pytest                  # suite completa (headless)
pytest tests/test_player.py -k short_hop -v
python tools/capture_screenshots.py
```

Los tests fuerzan `SDL_VIDEODRIVER=dummy` y `SDL_AUDIODRIVER=dummy`, así que no
abren ventana ni necesitan audio.

## Estilo

- Python 4 espacios, UTF-8, LF (`.editorconfig`).
- Nombres de clases en `PascalCase`, funciones/variables en `snake_case`.
- Mantén el tuning de física en `game/constants.py`.
- Las definiciones de ataques van en `ATTACK_LIBRARY` (`game/player.py`).
- Evita dependencias nuevas salvo que sean imprescindibles.
- Los textos visibles para el usuario están en inglés (UI del juego); la
  documentación puede estar en español.

## Qué tocar según el cambio

| Cambio | Archivos |
|---|---|
| Física, saltos, knockback | `game/constants.py`, `game/player.py` |
| Ataques y combos | `game/player.py` (`ATTACK_LIBRARY`, `_select_attack`) |
| Escenario | `game/stage.py` |
| Cámara / shake | `game/camera.py` |
| HUD / overlays | `game/ui.py` |
| Menús / ajustes | `game/scenes.py`, `game/widgets.py` |
| Persistencia | `game/app_settings.py` |
| Sonido | `game/sound.py` |
| Documentación | `README.md`, `docs/`, `CHANGELOG.md` |

## Tests

- Todo cambio de gameplay debe incluir un test en `tests/`.
- Para lógica pura usa `FakePlayer`/`Keys` como en los tests existentes.
- Para flujos completos añade un caso al smoke test con cuidado de no hacerlo
  lento.
- Antes de abrir el PR:

```bash
pytest
python -m compileall -q main.py game tests tools
```

## Flujo de git

1. Crea una rama desde `main`:
   - `feat/nombre-corto`
   - `fix/nombre-corto`
   - `docs/nombre-corto`
2. Haz commits pequeños y descriptivos. Se agradece Conventional Commits:
   - `feat: add up-air combo window`
   - `fix: correct short-hop velocity`
   - `docs: document attack data model`
3. Abre el PR contra `main` y rellena:
   - qué cambia y por qué;
   - cómo probarlo;
   - capturas si toca UI.

## Checklist del PR

- [ ] `pytest` pasa en local.
- [ ] El juego arranca con `python main.py`.
- [ ] Los cambios de balance están explicados.
- [ ] Se añadió/actualizó documentación si aplica.
- [ ] No se incluyen `settings.json`, `dist/`, `build/` ni caches.
- [ ] No se suben binarios grandes ni assets innecesarios.

## Reportar bugs

Incluye:

- sistema operativo y versión de Python;
- versión de `pygame-ce` (`python -c "import pygame; print(pygame.version.ver)"`);
- pasos para reproducir;
- qué esperabas y qué ocurrió;
- si es posible, una captura o el traceback.

## Licencia

El proyecto se distribuye bajo la **licencia MIT** (ver [`LICENSE`](LICENSE)).
Al enviar una contribución, confirmas que tienes derecho a aportar ese código y
aceptas que se distribuya bajo esa misma licencia.
