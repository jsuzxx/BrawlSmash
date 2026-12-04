"""Tests for the particle system bookkeeping."""
from game.particle import ParticleSystem


def test_emitters_create_effects_and_clear_removes_them():
    particles = ParticleSystem()
    particles.emit_hit_sparks(100, 100, facing=1, damage=12)
    particles.emit_shockwave(100, 100, (255, 0, 0), 12)
    particles.emit_damage_number(100, 80, 12, (255, 0, 0))

    assert particles._particles
    assert particles._shockwaves
    assert particles._texts

    particles.clear()

    assert particles._particles == []
    assert particles._shockwaves == []
    assert particles._texts == []


def test_effects_expire_after_their_lifetime():
    particles = ParticleSystem()
    particles.emit_landing_dust(100, 100)
    particles.emit_shockwave(100, 100, (0, 255, 0), 5)

    for _ in range(120):
        particles.update()

    assert particles._particles == []
    assert particles._shockwaves == []
