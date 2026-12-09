"""Conversión de cualquier día a 96 cuartos de hora (para la curva y el mapa de calor)."""
import extras


def test_dia_normal_queda_igual():
    assert extras.a_cuartos(list(range(96))) == list(range(96))


def test_cambio_de_hora_de_octubre_quita_la_hora_repetida():
    cuartos = extras.a_cuartos(list(range(100)))
    assert len(cuartos) == 96
    assert 12 not in cuartos and 15 not in cuartos  # la 2ª vez que se repiten las 02:00


def test_cambio_de_hora_de_marzo_deja_hueco():
    cuartos = extras.a_cuartos(list(range(92)))
    assert len(cuartos) == 96
    assert cuartos[8:12] == [None] * 4  # no existen las 02:00


def test_dias_antiguos_por_horas():
    assert extras.a_cuartos(list(range(24)))[:8] == [0, 0, 0, 0, 1, 1, 1, 1]
    assert len(extras.a_cuartos(list(range(23)))) == 96
    assert len(extras.a_cuartos(list(range(25)))) == 96


def test_formato_desconocido():
    assert extras.a_cuartos(list(range(50))) is None
