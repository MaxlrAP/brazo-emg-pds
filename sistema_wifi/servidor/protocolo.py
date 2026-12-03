"""Tramas TCP entre los ESP32 y el servidor (laptop o Raspberry Pi).

ESP32 de sensores -> servidor (puerto 5000), una trama cada 200 ms:

  Trama 'EM' (con recuantización RQ, la de recuantizacion_emg.m), 420 bytes:
    'E' 'M' | seq uint32 | t_ms uint32 | n uint16 |
    por canal (2): media uint16 | fe_cod uint8 | sat uint8 | yp int8[200]
    -> el servidor aplica RQ^-1 para recuperar las cuentas del ADC.

  Trama 'ER' (sin recuantizar, 12 bits completos), 812 bytes:
    'E' 'R' | seq uint32 | t_ms uint32 | n uint16 | adc uint16[2][200]

Todo en little-endian (el orden de bytes del ESP32).

Servidor -> ESP32 del brazo (puerto 5001), texto, una línea por mensaje:
    M <base> <hombro> <codo> <pinza>\n   ángulos objetivo en grados
    E 0|1\n                             deshabilita / habilita los drivers
    H\n                                 toma la posición actual como cero
ESP32 del brazo -> servidor:
    P <base> <hombro> <codo> <pinza>\n   posición real (grados), cada 200 ms

Descubrimiento automático: el servidor envía por UDP broadcast al puerto 5005,
cada segundo, el texto "EMGSRV 5000 5001". Los ESP32 escuchan ese mensaje y se
conectan a la IP de quien lo envió. Así el mismo firmware sirve con la laptop o
con la Raspberry Pi sin cambiar ninguna IP.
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
FE_MAX = 2.0              # el factor de escala se codifica de 0 a 2

PUERTO_SENSORES = 5000
PUERTO_BRAZO = 5001
PUERTO_DESCUBRIR = 5005

_CAB = struct.Struct("<2sIIH")       # marca, seq, t_ms, n
_CANAL = struct.Struct("<HBB")       # media, fe_cod, sat
TAM_CAB = _CAB.size                                            # 12 bytes
TAM_EM = TAM_CAB + N_CANALES * (_CANAL.size + N_BLOQUE)        # 420 bytes
TAM_ER = TAM_CAB + N_CANALES * N_BLOQUE * 2                    # 812 bytes


def rq(adc):
    """Recuantización de un bloque (lo que hace el ESP32). Devuelve (media, fe_cod, sat, yp)."""
    adc = np.asarray(adc, dtype=float)
    media = int(round(adc.mean()))
    sat = int(np.sum((adc <= 0) | (adc >= 2 ** R - 1)))
    x = (adc - media) / FACTOR
    fe = min(np.max(np.abs(x)), FE_MAX)
    fe_cod = max(int(np.ceil(fe / FE_MAX * QFE)), 1)
    yp = np.clip(np.round(x * QP / (fe_cod * FE_MAX / QFE)), -QP, QP).astype(np.int8)
    return media, fe_cod, min(sat, 255), yp


def rq_inversa(media, fe_cod, yp):
    """RQ^-1: reconstruye las cuentas del ADC a partir de la trama."""
    y = yp.astype(float) * (fe_cod * FE_MAX / QFE) / QP
    return media + y * FACTOR


def empaquetar_em(seq, t_ms, adc2):
    """adc2: array (2, 200) de cuentas. Trama con RQ (la usa el simulador)."""
    partes = [_CAB.pack(b"EM", seq, t_ms, N_BLOQUE)]
    for ch in range(N_CANALES):
        media, fe_cod, sat, yp = rq(adc2[ch])
        partes.append(_CANAL.pack(media, fe_cod, sat))
        partes.append(yp.tobytes())
    return b"".join(partes)


def empaquetar_er(seq, t_ms, adc2):
    return _CAB.pack(b"ER", seq, t_ms, N_BLOQUE) + np.asarray(adc2, "<u2").tobytes()


def tam_trama(marca):
    return {b"EM": TAM_EM, b"ER": TAM_ER}.get(marca)


def desempaquetar(trama):
    """Devuelve (seq, t_ms, adc (2, 200) en cuentas, saturadas, usa_rq)."""
    marca, seq, t_ms, n = _CAB.unpack_from(trama, 0)
    if n != N_BLOQUE:
        raise ValueError("trama inválida")
    if marca == b"ER":
        adc = np.frombuffer(trama, "<u2", count=2 * n, offset=TAM_CAB).reshape(2, n).astype(float)
        sat = int(np.sum((adc <= 0) | (adc >= 4095)))
        return seq, t_ms, adc, sat, False
    if marca != b"EM":
        raise ValueError("trama inválida")
    pos, adc, sat = TAM_CAB, [], 0
    for _ in range(N_CANALES):
        media, fe_cod, s = _CANAL.unpack_from(trama, pos)
        pos += _CANAL.size
        yp = np.frombuffer(trama, dtype=np.int8, count=n, offset=pos)
        pos += n
        adc.append(rq_inversa(media, fe_cod, yp))
        sat += s
    return seq, t_ms, np.array(adc), sat, True
