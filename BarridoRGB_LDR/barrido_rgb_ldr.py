"""
Captura por serial el barrido de combinaciones RGB + LDR que hace
BarridoRGB_LDR.ino, lo guarda en CSV y grafica la respuesta de
cada canal (LDR vs duty, con los otros dos canales en 0).

Uso:
    python barrido_rgb_ldr.py [--port COM8] [--baud 115200]
"""

import argparse
import csv
import sys
import time
from datetime import datetime
from pathlib import Path

import serial

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


class RawLogger:
    """Guarda TODO lo que llega crudo por serial, con timestamp, para
    poder depurar (p.ej. por qué nunca llegó READY) aunque el parseo
    del protocolo falle."""

    def __init__(self, path: Path):
        self.path = path
        self._f = path.open("w", encoding="utf-8", newline="")

    def log(self, raw_bytes: bytes):
        t = time.monotonic()
        text = raw_bytes.decode(errors="replace").rstrip("\r\n")
        self._f.write(f"[{t:9.3f}] {text}\n")
        self._f.flush()

    def close(self):
        self._f.close()


def read_line(ser: serial.Serial, logger: RawLogger):
    raw = ser.readline()
    if raw:
        logger.log(raw)
    return raw


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM8", help="Puerto serial (default: COM8)")
    parser.add_argument("--baud", type=int, default=115200, help="Baudios (default: 115200)")
    parser.add_argument("--timeout", type=float, default=60.0,
                         help="Segundos máximos a esperar el fin del barrido (default: 60)")
    parser.add_argument("--test", choices=["R", "G", "B"], default=None,
                         help="En vez del barrido completo, prueba un solo canal "
                              "parpadeando y muestra si la LDR lo sigue")
    return parser.parse_args()


def wait_for_ready(ser: serial.Serial, logger: RawLogger, timeout: float = 15.0):
    print("Esperando a que la placa esté lista (READY)...")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        raw = read_line(ser, logger)
        if not raw:
            continue
        line = raw.decode(errors="replace").strip()
        if line:
            print(f"  placa: {line!r}")
        if line == "READY":
            return True
    return False


def hard_reset(ser: serial.Serial):
    """Pulso explícito en RTS/DTR para forzar el reinicio del ESP32.

    Solo abrir el puerto a veces NO genera el flanco que dispara el
    auto-reset (depende de en qué estado quedó DTR/RTS de la conexión
    anterior). Forzamos una transición completa False->True->False
    para no depender de eso, con DTR en False para que arranque en
    modo normal (no en modo descarga)."""
    ser.dtr = False
    ser.rts = False
    time.sleep(0.1)
    ser.rts = True
    time.sleep(0.1)
    ser.rts = False
    time.sleep(0.1)


def run_channel_test(port: str, baud: int, channel: str, logger: RawLogger):
    print(f"Conectando a {port} @ {baud}...")
    with serial.Serial(port, baud, timeout=2) as ser:
        hard_reset(ser)
        if not wait_for_ready(ser, logger):
            print("La placa nunca mandó READY. ¿Está el sketch correcto subido?")
            print(f"Revisa el log crudo: {logger.path}")
            return

        cmd = f"TEST{channel}\n"
        print(f"Mandando {cmd.strip()}...")
        ser.write(cmd.encode())

        print(f"\n{'ESTADO':<8}{'LDR':>10}")
        on_vals, off_vals = [], []
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            raw = read_line(ser, logger)
            if not raw:
                continue
            line = raw.decode(errors="replace").strip()
            if not line:
                continue
            if line.startswith("#") or line == "TEST,ON,LDR":
                print(line)
                continue
            if line == "TESTEND":
                break
            parts = line.split(",")
            if len(parts) != 3 or parts[0] != "TEST":
                continue
            on = parts[1] == "1"
            val = float(parts[2])
            (on_vals if on else off_vals).append(val)
            bar = "#" * int(val / 20)
            print(f"{'ENCENDIDO' if on else 'apagado':<9}{val:>8.1f}  {bar}")

        if on_vals and off_vals:
            avg_on = sum(on_vals) / len(on_vals)
            avg_off = sum(off_vals) / len(off_vals)
            print(f"\nPromedio encendido: {avg_on:.1f}   Promedio apagado: {avg_off:.1f}")
            print(f"Diferencia: {avg_on - avg_off:.1f}")
            if avg_on - avg_off > 20:
                print("-> La LDR SÍ está viendo el canal, se ve una diferencia clara.")
            else:
                print("-> La LDR NO distingue encendido/apagado: revisa cableado o posición.")


def capture(port: str, baud: int, timeout: float, logger: RawLogger):
    print(f"Conectando a {port} @ {baud}...")
    with serial.Serial(port, baud, timeout=2) as ser:
        hard_reset(ser)
        if not wait_for_ready(ser, logger):
            print("La placa nunca mandó READY. ¿Está el sketch correcto subido?")
            print(f"Revisa el log crudo: {logger.path}")
            return []

        print("Mandando START...")
        ser.write(b"START\n")

        rows = []
        header_seen = False
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            raw = read_line(ser, logger)
            if not raw:
                continue
            line = raw.decode(errors="replace").strip()
            if not line:
                continue

            if line.startswith("#"):
                print(line)
                continue
            if line == "R,G,B,LDR,BASE":
                header_seen = True
                print("Barrido iniciado, capturando...")
                continue
            if line == "END":
                print(f"Barrido terminado: {len(rows)} combinaciones capturadas.")
                return rows
            if not header_seen:
                # ruido de arranque (banner de boot del ESP32, etc.)
                continue

            parts = line.split(",")
            if len(parts) != 5:
                print(f"  (línea rara, ignorada: {line!r})")
                continue
            try:
                r, g, b = int(parts[0]), int(parts[1]), int(parts[2])
                ldr = float(parts[3])
                base = float(parts[4])
            except ValueError:
                print(f"  (línea rara, ignorada: {line!r})")
                continue

            rows.append((r, g, b, ldr, base))
            if len(rows) % 20 == 0:
                print(f"  ... {len(rows)} combinaciones")

        print("Se agotó el tiempo de espera antes de ver 'END'.")
        return rows


def save_csv(rows, out_path: Path):
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        # Excel en español usa ";" como separador de columnas (la coma
        # la usa como separador decimal). Esta línea es una directiva
        # que Excel reconoce para forzar "," como separador de todos
        # modos, así el CSV se abre bien separado sin tocar el locale.
        f.write("sep=,\n")
        writer = csv.writer(f)
        writer.writerow(["R", "G", "B", "LDR", "BASE"])
        writer.writerows(rows)
    print(f"Guardado: {out_path}")


def summarize(rows):
    if not rows:
        print("No hay datos para resumir.")
        return

    # LDR ya viene como delta (on - base) calculado en el firmware,
    # medido justo antes de cada combinación.
    by_rgb = {(r, g, b): ldr for r, g, b, ldr, _base in rows}

    max_duty = max(max(r, g, b) for r, g, b, _, _ in rows)

    def pure_delta(idx):
        key = [0, 0, 0]
        key[idx] = max_duty
        return by_rgb.get(tuple(key))

    deltas = [pure_delta(0), pure_delta(1), pure_delta(2)]
    names = ["ROJO", "VERDE", "AZUL"]

    print("\n=== Resumen (canal puro a full duty, delta ya sin ambiente) ===")
    valid = [(n, d) for n, d in zip(names, deltas) if d is not None]
    for n, d in zip(names, deltas):
        print(f"  {n:<5} delta = {d if d is not None else 'sin dato'}")

    if len(valid) == 3 and min(d for _, d in valid) > 1.0:
        min_delta = min(d for _, d in valid)
        print("\nPERCEP_WEIGHT sugeridos (canal más débil = referencia):")
        for n, d in zip(names, deltas):
            print(f"  PERCEP_WEIGHT_{n[0]} = {min_delta / d:.2f}f")
    else:
        print("\nDeltas muy chicos o en cero: revisa que el LED encienda de verdad")
        print("y que la LDR lo esté viendo antes de confiar en estos números.")


def plot(rows, out_path: Path):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib no está instalado, me salto la gráfica.")
        return

    by_rgb = {(r, g, b): ldr for r, g, b, ldr, _base in rows}

    def pure_series(idx):
        pts = []
        for (r, g, b), ldr in by_rgb.items():
            key = [r, g, b]
            others = key[:idx] + key[idx + 1:]
            if all(v == 0 for v in others):
                pts.append((key[idx], ldr))
        return sorted(pts)

    labels = ["Rojo", "Verde", "Azul"]
    colors = ["tab:red", "tab:green", "tab:blue"]

    fig, ax = plt.subplots(figsize=(7, 5))
    for idx, (label, color) in enumerate(zip(labels, colors)):
        series = pure_series(idx)
        if not series:
            continue
        xs = [p[0] for p in series]
        ys = [p[1] for p in series]
        ax.plot(xs, ys, marker="o", color=color, label=label)

    ax.set_xlabel("Duty PWM (canal puro, otros en 0)")
    ax.set_ylabel("Lectura LDR (u.a.)")
    ax.set_title("Respuesta de luz percibida por canal")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    print(f"Gráfica guardada: {out_path}")


def main():
    args = parse_args()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(__file__).parent

    if args.test:
        log_path = out_dir / f"test_{args.test}_{stamp}_raw.log"
        logger = RawLogger(log_path)
        try:
            run_channel_test(args.port, args.baud, args.test, logger)
        finally:
            logger.close()
        return

    log_path = out_dir / f"barrido_rgb_{stamp}_raw.log"

    logger = RawLogger(log_path)
    try:
        rows = capture(args.port, args.baud, args.timeout, logger)
    finally:
        logger.close()

    if not rows:
        print("No se capturó nada.")
        sys.exit(1)

    csv_path = out_dir / f"barrido_rgb_{stamp}.csv"
    png_path = out_dir / f"barrido_rgb_{stamp}.png"

    save_csv(rows, csv_path)
    summarize(rows)
    plot(rows, png_path)


if __name__ == "__main__":
    main()
