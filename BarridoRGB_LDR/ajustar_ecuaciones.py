"""
Toma el CSV del barrido (barrido_rgb_ldr.py) y ajusta, por canal, un
polinomio que convierte brillo deseado (0-1) -> duty PWM (0-4095),
usando solo los puntos donde ESE canal se movió solo (los otros dos
en 0). Imprime el código C++ listo para pegar en writeChannel() de
PotenciaRapidaRGB_FFT.ino, reemplazando pow(value,GAMMA)*weight por
la ecuación medida de verdad.

Uso:
    python ajustar_ecuaciones.py [ruta_al_csv]
    (si no se pasa ruta, usa el CSV barrido_rgb_*.csv más reciente
    de esta carpeta)
"""

import sys
from pathlib import Path

import numpy as np

DEGREE = 3           # grado del polinomio (3 = cúbico, buen balance)
LED_DUTY_MAX = 4095


def find_latest_csv() -> Path:
    candidates = sorted(Path(__file__).parent.glob("barrido_rgb_*.csv"))
    if not candidates:
        print("No encontré ningún barrido_rgb_*.csv en esta carpeta.")
        sys.exit(1)
    return candidates[-1]


def load_rows(csv_path: Path):
    rows = []
    with csv_path.open(encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("sep=") or line.startswith("R,G,B"):
                continue
            parts = line.split(",")
            if len(parts) != 5:
                continue
            r, g, b, ldr, base = parts
            rows.append((int(r), int(g), int(b), float(ldr)))
    return rows


def pure_channel_points(rows, idx):
    """(duty, delta) del canal idx con los otros dos en 0, incluye (0,0)."""
    pts = []
    for r, g, b, ldr in rows:
        key = [r, g, b]
        others = key[:idx] + key[idx + 1:]
        if all(v == 0 for v in others):
            pts.append((key[idx], ldr))
    pts.sort()
    return pts


def fit_channel(pts):
    duties = np.array([p[0] for p in pts], dtype=float)
    deltas = np.array([p[1] for p in pts], dtype=float)

    max_delta = deltas.max()
    if max_delta < 1.0:
        return None

    duty_norm = duties / LED_DUTY_MAX
    bright_norm = np.clip(deltas / max_delta, 0.0, 1.0)

    # Ecuación que de verdad usa el firmware: brillo deseado (0-1) -> duty.
    # Se fuerza a pasar por (0,0) y (1,1) agregando esos puntos con más
    # peso, para que brillo=0 dé duty=0 y brillo=1 dé el duty máximo.
    bx = np.concatenate([bright_norm, [0.0, 1.0]])
    by = np.concatenate([duty_norm, [0.0, 1.0]])
    weights = np.concatenate([np.ones(len(bright_norm)), [5.0, 5.0]])

    coeffs = np.polyfit(bx, by, DEGREE, w=weights)  # de mayor a menor grado
    return coeffs, duty_norm, bright_norm, max_delta


def coeffs_to_cpp(name: str, coeffs) -> str:
    # coeffs viene de mayor a menor grado: c[0]*x^n + ... + c[n]
    terms = []
    n = len(coeffs) - 1
    for i, c in enumerate(coeffs):
        power = n - i
        terms.append(f"{c:.6f}f{'' if power == 0 else f' * powf(v, {power}.0f)'}")
    body = " + ".join(terms)
    return (
        f"float duty_{name}(float v) {{\n"
        f"  v = constrain(v, 0.0f, 1.0f);\n"
        f"  float d = {body};\n"
        f"  return constrain(d, 0.0f, 1.0f) * LED_DUTY_MAX;\n"
        f"}}"
    )


def main():
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else find_latest_csv()
    print(f"Usando: {csv_path}")
    rows = load_rows(csv_path)
    print(f"{len(rows)} filas cargadas.\n")

    names = ["R", "G", "B"]
    results = {}
    for idx, name in enumerate(names):
        pts = pure_channel_points(rows, idx)
        fit = fit_channel(pts)
        if fit is None:
            print(f"Canal {name}: sin señal suficiente, no se pudo ajustar.")
            continue
        coeffs, duty_norm, bright_norm, max_delta = fit
        results[name] = (coeffs, duty_norm, bright_norm, max_delta, pts)

        resid = np.polyval(coeffs, bright_norm) - duty_norm
        print(f"--- Canal {name} ---")
        print(f"  Puntos usados: {len(pts)}   Delta máximo medido: {max_delta:.1f}")
        print(f"  Error máximo del ajuste (duty normalizado): {np.max(np.abs(resid)):.4f}")
        print(coeffs_to_cpp(name, coeffs))
        print()

    plot(results)


def plot(results):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib no instalado, me salto la gráfica.")
        return

    fig, axes = plt.subplots(1, len(results), figsize=(5 * len(results), 4))
    if len(results) == 1:
        axes = [axes]

    colors = {"R": "tab:red", "G": "tab:green", "B": "tab:blue"}
    for ax, (name, (coeffs, duty_norm, bright_norm, _max_delta, _pts)) in zip(axes, results.items()):
        xs = np.linspace(0, 1, 200)
        ys = np.clip(np.polyval(coeffs, xs), 0, 1)
        ax.plot(xs, ys, color=colors.get(name, "black"), label="ajuste")
        ax.scatter(bright_norm, duty_norm, color="black", s=15, zorder=5, label="medido")
        ax.set_xlabel("Brillo deseado (0-1)")
        ax.set_ylabel("Duty normalizado (0-1)")
        ax.set_title(f"Canal {name}")
        ax.legend()
        ax.grid(True, alpha=0.3)

    fig.tight_layout()
    out_path = Path(__file__).parent / "ecuaciones_ajuste.png"
    fig.savefig(out_path, dpi=150)
    print(f"Gráfica guardada: {out_path}")


if __name__ == "__main__":
    main()
