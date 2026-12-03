"""Captura la señal EMG que envía el ESP32 por el puerto serie y la guarda en CSV.

Uso:
    python captura.py --puerto COM5 --segundos 10 --etiqueta puno_cerrado
    python captura.py --puerto /dev/ttyUSB0 --segundos 10 --etiqueta reposo

Requisitos: pip install pyserial
"""
import argparse
import csv
import time
from datetime import datetime

import serial


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", required=True, help="COM5 en Windows, /dev/ttyUSB0 en Linux")
    ap.add_argument("--baudios", type=int, default=921600)
    ap.add_argument("--segundos", type=float, default=10.0)
    ap.add_argument("--etiqueta", default="prueba", help="gesto o condición: reposo, puno_cerrado...")
    args = ap.parse_args()

    nombre = f"emg_{args.etiqueta}_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with serial.Serial(args.puerto, args.baudios, timeout=1) as ser, open(nombre, "w", newline="") as f:
        ser.reset_input_buffer()
        w = csv.writer(f)
        w.writerow(["t_us", "ch1_mV", "ch2_mV"])
        n, malas = 0, 0
        t_fin = time.time() + args.segundos
        print(f"Grabando {args.segundos} s en {nombre} ...")
        while time.time() < t_fin:
            linea = ser.readline().decode(errors="ignore").strip()
            partes = linea.split(",")
            if len(partes) != 3 or not partes[0].isdigit():
                malas += 1
                continue
            w.writerow(partes)
            n += 1
    print(f"Listo: {n} muestras (~{n / args.segundos:.0f} Hz efectivos), {malas} líneas descartadas.")


if __name__ == "__main__":
    main()
