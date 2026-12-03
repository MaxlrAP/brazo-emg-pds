"""Simula al ESP32: genera EMG sintético de 2 canales, aplica RQ por bloques de 200 ms
y envía las tramas por socket TCP al servidor, en tiempo real.
Sirve para probar el servidor y la página web sin el hardware.

Uso:
    python3 simulador_esp32.py 127.0.0.1                # misma Raspberry Pi
    python3 simulador_esp32.py 192.168.4.10 --perdida 0.01
"""
import argparse
import socket
import time

import numpy as np

import protocolo as pr
from procesamiento import senal_sintetica


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ip", help="IP de la Raspberry Pi")
    ap.add_argument("--puerto", type=int, default=5000)
    ap.add_argument("--duracion", type=float, default=30.0)
    ap.add_argument("--perdida", type=float, default=0.0, help="fracción de bloques que no se envían")
    ap.add_argument("--rapido", action="store_true", help="no esperar 200 ms entre tramas")
    a = ap.parse_args()

    adc, _ = senal_sintetica(a.duracion)
    rng = np.random.default_rng(0)
    cli = socket.socket(socket.AF_INET, socket.SOCK_STREAM)    # socket cliente
    cli.connect((a.ip, a.puerto))
    t0 = time.time()
    for seq in range(adc.shape[0] // pr.N_BLOQUE):
        bloque = adc[seq * pr.N_BLOQUE:(seq + 1) * pr.N_BLOQUE]
        if rng.random() >= a.perdida:
            trama = pr.empaquetar(seq, seq * 200, [pr.rq(bloque[:, c]) for c in range(2)])
            cli.sendall(trama)
        if not a.rapido:
            time.sleep(max(0.0, t0 + (seq + 1) * 0.2 - time.time()))
    cli.close()
    print(f"Enviados {seq + 1} bloques ({(seq + 1) * pr.TAM_TRAMA} bytes).")


if __name__ == "__main__":
    main()
