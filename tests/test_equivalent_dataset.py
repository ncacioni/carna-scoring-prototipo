"""Pruebas del generador del conjunto equivalente (scripts/generate_equivalent_dataset.py)."""

import pandas as pd

from scripts.generate_equivalent_dataset import check_against_original, generate
from src.constants import ACCEPTED, DOMAINS


def test_rates_match_original_file():
    assert check_against_original() == []


def test_same_seed_same_dataset():
    pd.testing.assert_frame_equal(generate(seed=42), generate(seed=42))
    assert not generate(seed=42).equals(generate(seed=43))


def test_domains_and_exclusion_rules():
    df = generate(rows=5000)
    for column, values in DOMAINS.items():
        if column in df:
            assert set(df[column]) <= set(values)
    excluded = df[(df.area_practica == "Otro") | (df.estado_prescripcion == "Vencido")]
    assert len(excluded) and (excluded.resultado_admision != ACCEPTED).all()
