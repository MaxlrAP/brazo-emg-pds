"""Formato de la trama TCP entre el ESP32 (cliente) y la Raspberry Pi (servidor),
recuantización por bloques (RQ) y recuantización inversa (RQ^-1).

Es la misma recuantización de recuantizacion_emg.m:
    r = 12 bits (ADC), rp = 6 bits por muestra, rfe = 6 bits de factor de escala,
    bloques de 200 ms (200 muestras a 1 kHz).

Trama (little-endian), una cada 200 ms, 420 bytes:
    'E' 'M'                 2 bytes  marca de inicio
    seq        uint32       4 bytes  número de bloque (detecta bloques perdidos)
    t_ms       uint32       4 bytes  millis() del ESP32 al inicio del bloque
    n          uint16       2 bytes  muestras por canal (200)
    por cada canal (2 veces):
        media  uint16       2 bytes  nivel DC del bloque en cuentas (≈2048)
        fe_cod uint8        1 byte   factor de escala cuantizado (1..63, 0..2)
        sat    uint8        1 byte   muestras recortadas (0 o 4095) en el bloque
        yp     int8 x n   200 bytes  muestras recuantizadas (-31..31)
"""
import struct

import numpy as np

FS = 1000                 # Hz por canal
N_BLOQUE = 200            # muestras por bloque (200 ms)
N_CANALES = 2
R = 12                    # bits del ADC
RP = 6                    # bits por muestra recuantizada
RFE = 6                   # bits del factor de escala
FACTOR = 2 ** R / 2 - 1   # 2047
QP = 2 ** (RP - 1) - 1    # 31
QFE = 2 ** RFE - 1        # 63
FE_MAX = 2.0              # el factor de escala se codifica de 0 a 2 (ver rq)

_CAB = struct.Struct("<2sIIH")       # marca, seq, t_ms, n
_CANAL = struct.Struct("<HBB")       # media, fe_cod, sat
TAM_TRAMA = _CAB.size + N_CANALES * (_CANAL.size + N_BLOQUE)   # 420 bytes


def rq(adc):
    """Recuantización de un bloque (lo que hace el ESP32 antes de transmitir).

    adc: códigos del ADC (0..4095) de un canal.
    Devuelve (media, fe_cod, sat, yp).
    """
    adc = np.asarray(adc, dtype=float)
    media = int(round(adc.mean()))
    sat = int(np.sum((adc <= 0) | (adc >= 2 ** R - 1)))
    x = (adc - media) / FACTOR
    # Con una contracción fuerte la media del bloque se aleja de 2048 y |x| puede
    # superar 1; por eso el factor se codifica en el rango 0..FE_MAX y no 0..1.
    fe = min(np.max(np.abs(x)), FE_MAX)             # factor de escala del bloque
    fe_cod = max(int(np.ceil(fe / FE_MAX * QFE)), 1)    # 1..63
    yp = np.clip(np.round(x * QP / (fe_cod * FE_MAX / QFE)), -QP, QP).astype(np.int8)
    return media, fe_cod, min(sat, 255), yp


def rq_inversa(media, fe_cod, yp):
    """RQ^-1: reconstruye los códigos del ADC a partir de la trama recibida."""
    y = yp.astype(float) * (fe_cod * FE_MAX / QFE) / QP
    return media + y * FACTOR                       # cuentas del ADC (float)


def empaquetar(seq, t_ms, canales):
    """canales: lista de tuplas (media, fe_cod, sat, yp). Usado por el simulador."""
    partes = [_CAB.pack(b"EM", seq, t_ms, N_BLOQUE)]
    for media, fe_cod, sat, yp in canales:
        partes.append(_CANAL.pack(media, fe_cod, sat))
        partes.append(np.asarray(yp, dtype=np.int8).tobytes())
    return b"".join(partes)


def desempaquetar(trama):
    """Devuelve (seq, t_ms, lista de (media, fe_cod, sat, yp))."""
    marca, seq, t_ms, n = _CAB.unpack_from(trama, 0)
    if marca != b"EM" or n != N_BLOQUE:
        raise ValueError("trama inválida")
    pos = _CAB.size
    canales = []
    for _ in range(N_CANALES):
        media, fe_cod, sat = _CANAL.unpack_from(trama, pos)
        pos += _CANAL.size
        yp = np.frombuffer(trama, dtype=np.int8, count=n, offset=pos)
        pos += n
        canales.append((media, fe_cod, sat, yp))
    return seq, t_ms, canales


def snr_db(x, y):
    """SNR de la recuantización: 10·log10(E_x / E_error), con la señal sin DC."""
    x = np.asarray(x, float) - np.mean(x)
    y = np.asarray(y, float) - np.mean(y)
    return 10 * np.log10(np.sum(x ** 2) / max(np.sum((x - y) ** 2), 1e-12))
