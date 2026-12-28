"""
Ajusta R(t), G(t), B(t): tres ecuaciones que, dado un brillo/
iluminancia deseado t (0-1, correlacionado con la potencia del
sonido), devuelven la combinación RGB real que MIDIÓ esa
iluminancia en el barrido completo (BarridoRGB_LDR.ino, las 729
combinaciones, no solo los canales puros).

Se ordenan las 729 filas por iluminancia medida y se ajusta un
polinomio para cada canal en función de esa posición (0=apagado,
1=máxima iluminancia medida). Como el orden mezcla combinaciones de
distintos matices, la curva resultante SÍ varía de color a lo largo
del rango de brillo -no queda "blanco" fijo-, pero siempre reproduce
una iluminancia real medida, no inventada.

Uso:
    python ajustar_color_por_potencia.py [ruta_al_csv]
"""

import sys
from pathlib import Path

import numpy as np

DEGREE = 6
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


def coeffs_to_cpp(name: str, coeffs) -> str:
    n = len(coeffs) - 1
    terms = []
    for i, c in enumerate(coeffs):
        power = n - i
        terms.append(f"{c:.6f}f{'' if power == 0 else f' * powf(t, {power}.0f)'}")
    body = " + ".join(terms)
    return (
        f"float duty01_{name}_porPotencia(float t) {{\n"
        f"  t = constrain(t, 0.0f, 1.0f);\n"
        f"  float d = {body};\n"
        f"  return constrain(d, 0.0f, 1.0f);\n"
        f"}}"
    )


def main():
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else find_latest_csv()
    print(f"Usando: {csv_path}")
    rows = load_rows(csv_path)
    print(f"{len(rows)} filas cargadas.\n")

    rows.sort(key=lambda row: row[3])  # ordena por LDR medido, ascendente
    ldr = np.array([row[3] for row in rows], dtype=float)
    r = np.array([row[0] for row in rows], dtype=float) / LED_DUTY_MAX
    g = np.array([row[1] for row in rows], dtype=float) / LED_DUTY_MAX
    b = np.array([row[2] for row in rows], dtype=float) / LED_DUTY_MAX

    max_ldr = ldr.max()
    t = ldr / max_ldr  # 0..1, posición en el ranking de iluminancia real

    print(f"Iluminancia máxima medida: {max_ldr:.1f}\n")

    results = {}
    for name, series in [("R", r), ("G", g), ("B", b)]:
        coeffs = np.polyfit(t, series, DEGREE)
        pred = np.polyval(coeffs, t)
        err = np.abs(pred - series)
        print(f"--- Canal {name} ---")
        print(f"  Error medio: {err.mean():.4f}   Error máximo: {err.max():.4f}")
        print(coeffs_to_cpp(name, coeffs))
        print()
        results[name] = (coeffs, t, series)

    plot(results)


def plot(results):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib no instalado, me salto la gráfica.")
        return

    fig, ax = plt.subplots(figsize=(8, 5))
    colors = {"R": "tab:red", "G": "tab:green", "B": "tab:blue"}
    xs = np.linspace(0, 1, 400)
    for name, (coeffs, t, series) in results.items():
        ax.scatter(t, series, color=colors[name], s=8, alpha=0.4)
        ys = np.clip(np.polyval(coeffs, xs), 0, 1)
        ax.plot(xs, ys, color=colors[name], label=name, linewidth=2)

    ax.set_xlabel("Iluminancia deseada (0-1, correlacionada a la potencia del sonido)")
    ax.set_ylabel("Duty normalizado (0-1)")
    ax.set_title("R(t), G(t), B(t): combinación real que reproduce cada iluminancia")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    out_path = Path(__file__).parent / "color_por_potencia.png"
    fig.savefig(out_path, dpi=150)
    print(f"Gráfica guardada: {out_path}")


if __name__ == "__main__":
    main()
