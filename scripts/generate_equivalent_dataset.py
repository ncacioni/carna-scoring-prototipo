"""Genera un conjunto de consultas EQUIVALENTE al simulado, con probabilidades explícitas y semilla fija.

IMPORTANTE: este programa NO produjo data/Carna_Dataset_Simulado.xlsx, que es el archivo con el que se entrenó
el modelo. Ese archivo se generó con una herramienta de IA generativa a partir de casos del estudio sin datos
personales, y no se conserva un programa que lo regenere. Este script se escribió después: toma las frecuencias
y tasas OBSERVADAS en ese archivo y las usa como probabilidades para crear otro conjunto con el mismo
comportamiento. No modifica ni reemplaza al original, ni interviene en la aplicación.

Uso:
    python -m scripts.generate_equivalent_dataset                    # escribe data/Carna_Dataset_Equivalente.csv
    python -m scripts.generate_equivalent_dataset --seed 7 --rows 500 --output otro.csv
    python -m scripts.generate_equivalent_dataset --check            # compara estas tasas con el archivo original

Simplificaciones: las variables de entrada se sortean de forma independiente (salvo el tipo de reclamo y el
monto, que dependen del área), y no se generan el motivo de rechazo, el socio evaluador ni el resultado final.
"""

import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from src.constants import ACCEPTED, REJECTED
from src.features import load_dataset

DEFAULT_SEED = 42
DEFAULT_ROWS = 1224
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "data" / "Carna_Dataset_Equivalente.csv"
START_DATE, END_DATE = date(2024, 9, 1), date(2026, 8, 31)

# --- Frecuencias observadas (cantidad de consultas sobre 1224) ---
CHANNEL_COUNTS = {"Formulario web": 529, "Teléfono": 448, "Referido": 247}
JURISDICTION_COUNTS = {"CABA": 581, "Provincia de Buenos Aires": 571, "Otra": 72}
DOCUMENTATION_COUNTS = {"Completa": 424, "Parcial": 614, "Ninguna": 186}
# Solo áreas que atiende el estudio; en el área "Otro" el plazo siempre es "No aplica".
LIMITATION_COUNTS = {"Vigente": 954, "Por vencer (menos de 6 meses)": 153, "Vencido": 88}
MISSING_AMOUNT_RATE = 138 / 1224

CLAIM_TYPE_COUNTS = {
    "Civil": {
        "Alquileres impagos (canon individual)": 76, "Cobro de deuda": 72, "Responsabilidad profesional": 57,
        "Incumplimiento contractual": 56, "Daños por filtraciones": 55, "Reclamo de daños y perjuicios": 55,
        "Daños por accidente de tránsito": 53,
    },
    "Laboral": {
        "Diferencias salariales por trabajo no registrado": 76, "Despido sin causa": 67, "Horas extras impagas": 66,
        "Indemnización por despido": 65, "Prestaciones por accidente de trabajo": 64,
        "Créditos laborales por acoso": 61, "Diferencias salariales": 61,
    },
    "Consumidor": {
        "Reintegro contractual de prestación": 54, "Débitos no reconocidos": 51, "Daños por producto defectuoso": 47,
        "Reintegro por cobros bancarios indebidos": 42, "Servicio técnico contratado e incumplido": 41,
        "Servicio no prestado": 40, "Incumplimiento de oferta": 36,
    },
    "Otro": {"Sucesión compleja": 9, "Conflicto tributario": 8, "Consulta penal": 6, "Trámite migratorio": 6},
}

# Quintiles del monto por área, en millones de pesos (mínimo, 20 %, 40 %, 60 %, 80 %, máximo).
AMOUNT_QUINTILES = {
    "Civil": [1.26, 5.10, 8.84, 12.52, 16.10, 23.28],
    "Laboral": [1.86, 6.94, 12.57, 17.38, 23.03, 32.55],
    "Consumidor": [0.31, 1.04, 1.83, 2.54, 3.40, 4.82],
    "Otro": [0.70, 3.68, 5.12, 6.40, 8.62, 10.90],
}

# --- Reglas y tasas de admisión ---
# Reglas de exclusión: área "Otro" o plazo "Vencido" -> siempre Rechazada.
# En las demás consultas, aceptadas / total según documentación y jurisdicción.
ACCEPTANCE_COUNTS = {
    ("Completa", "CABA"): (173, 196), ("Completa", "Provincia de Buenos Aires"): (154, 176), ("Completa", "Otra"): (2, 22),
    ("Parcial", "CABA"): (175, 250), ("Parcial", "Provincia de Buenos Aires"): (186, 262), ("Parcial", "Otra"): (6, 31),
    ("Ninguna", "CABA"): (8, 82), ("Ninguna", "Provincia de Buenos Aires"): (9, 72), ("Ninguna", "Otra"): (0, 16),
}


def _draw(rng: np.random.Generator, counts: dict, size: int) -> np.ndarray:
    weights = np.array(list(counts.values()), dtype=float)
    return rng.choice(list(counts), size=size, p=weights / weights.sum())


def acceptance_probability(area: str, limitation: str, documentation: str, jurisdiction: str) -> float:
    if area == "Otro" or limitation == "Vencido":
        return 0.0
    accepted, total = ACCEPTANCE_COUNTS[(documentation, jurisdiction)]
    return accepted / total


def generate(rows: int = DEFAULT_ROWS, seed: int = DEFAULT_SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    offsets = np.sort(rng.integers(0, (END_DATE - START_DATE).days + 1, size=rows))
    areas = _draw(rng, {area: sum(types.values()) for area, types in CLAIM_TYPE_COUNTS.items()}, rows)

    # monto: posición uniforme entre quintiles, redondeado a 10.000 pesos
    quantile_positions = rng.random(rows)
    amounts = np.array([np.interp(u, np.linspace(0, 1, 6), AMOUNT_QUINTILES[area])
                        for u, area in zip(quantile_positions, areas)])
    amounts = np.round(amounts * 1e6, -4)
    amounts[rng.random(rows) < MISSING_AMOUNT_RATE] = np.nan

    df = pd.DataFrame({
        # prefijo E- para que no se confunda con los identificadores C- del conjunto original
        "id_consulta": [f"E-{i:05d}" for i in range(1, rows + 1)],
        "fecha_consulta": [START_DATE + timedelta(days=int(offset)) for offset in offsets],
        "canal_ingreso": _draw(rng, CHANNEL_COUNTS, rows),
        "area_practica": areas,
        "tipo_reclamo": [_draw(rng, CLAIM_TYPE_COUNTS[area], 1)[0] for area in areas],
        "jurisdiccion": _draw(rng, JURISDICTION_COUNTS, rows),
        "monto_estimado": amounts,
        "estado_prescripcion": np.where(areas == "Otro", "No aplica", _draw(rng, LIMITATION_COUNTS, rows)),
        "documentacion_aportada": _draw(rng, DOCUMENTATION_COUNTS, rows),
    })
    probabilities = [acceptance_probability(*values) for values in
                     zip(df.area_practica, df.estado_prescripcion, df.documentacion_aportada, df.jurisdiccion)]
    df["resultado_admision"] = np.where(rng.random(rows) < probabilities, ACCEPTED, REJECTED)
    return df


def check_against_original() -> list[str]:
    """Devuelve las diferencias entre las frecuencias escritas arriba y las del archivo original (vacío = coinciden)."""
    df = load_dataset()
    served = df[df.area_practica != "Otro"]
    eligible = served[served.estado_prescripcion != "Vencido"]
    accepted = eligible.resultado_admision == ACCEPTED
    groups = eligible.assign(accepted=accepted).groupby(["documentacion_aportada", "jurisdiccion"]).accepted
    excluded = df.drop(eligible.index)

    comparisons = {
        "canal_ingreso": (CHANNEL_COUNTS, df.canal_ingreso.value_counts().to_dict()),
        "jurisdiccion": (JURISDICTION_COUNTS, df.jurisdiccion.value_counts().to_dict()),
        "documentacion_aportada": (DOCUMENTATION_COUNTS, df.documentacion_aportada.value_counts().to_dict()),
        "estado_prescripcion": (LIMITATION_COUNTS, served.estado_prescripcion.value_counts().to_dict()),
        "tipo_reclamo": (CLAIM_TYPE_COUNTS, {a: g.tipo_reclamo.value_counts().to_dict()
                                             for a, g in df.groupby("area_practica")}),
        "montos faltantes": (round(MISSING_AMOUNT_RATE * len(df)), int(df.monto_estimado.isna().sum())),
        "admisión": (ACCEPTANCE_COUNTS, {k: (int(v.sum()), len(v)) for k, v in groups}),
        "aceptadas en grupos excluidos": (0, int((excluded.resultado_admision == ACCEPTED).sum())),
    }
    return [f"{name}: programa {ours} / archivo {theirs}" for name, (ours, theirs) in comparisons.items() if ours != theirs]


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera un conjunto equivalente al simulado (no es el original).")
    parser.add_argument("--rows", type=int, default=DEFAULT_ROWS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="compara las tasas con el archivo original y termina")
    args = parser.parse_args()

    if args.check:
        differences = check_against_original()
        print("\n".join(differences) or "Las frecuencias del programa coinciden con las del archivo original.")
        raise SystemExit(bool(differences))

    df = generate(args.rows, args.seed)
    df.to_csv(args.output, index=False, encoding="utf-8-sig")
    print(f"{len(df)} consultas ({(df.resultado_admision == ACCEPTED).mean():.1%} aceptadas) -> {args.output}")


if __name__ == "__main__":
    main()
