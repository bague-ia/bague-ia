"""Protocole BLE GATT partagé entre /ring-simulator, /ios-bridge et /firmware."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

DEVICE_NAME = "BagueIA-Ring"

# UUIDs compatibles BLE GATT / CoreBluetooth / ArduinoBLE (XIAO nRF52840 Sense)
SERVICE_UUID = "19B10000-E8F2-537E-4F6C-D104768A1214"
AUDIO_CHAR_UUID = "19B10001-E8F2-537E-4F6C-D104768A1214"
STATUS_CHAR_UUID = "19B10002-E8F2-537E-4F6C-D104768A1214"
CONTROL_CHAR_UUID = "19B10003-E8F2-537E-4F6C-D104768A1214"

# Format audio cible (compatible Apple SFSpeechRecognizer & XIAO PDM mic)
SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH_BYTES = 2  # 16-bit PCM
DURATION_SECONDS = 7
EXPECTED_PCM_BYTES = SAMPLE_RATE * CHANNELS * SAMPLE_WIDTH_BYTES * DURATION_SECONDS  # 224 000 octets

# Taille de charge utile par notification BLE (2 octets d'index + 180 octets audio = 182 octets < MTU 185 iOS)
DEFAULT_CHUNK_PAYLOAD_BYTES = 180
HEADER_STRUCT = struct.Struct(">H")  # uint16 big-endian (0..65535)


@dataclass
class AudioTransferMeta:
    total_bytes: int
    sample_rate: int = SAMPLE_RATE
    channels: int = CHANNELS
    bits_per_sample: int = SAMPLE_WIDTH_BYTES * 8


def encode_start_message(total_bytes: int) -> bytes:
    """Construit le message de contrôle START envoyé sur STATUS_CHAR_UUID."""
    return f"START:{total_bytes}:{SAMPLE_RATE}:{CHANNELS}:{SAMPLE_WIDTH_BYTES * 8}".encode("utf-8")


def encode_end_message(total_chunks: int, wav_bytes: bytes) -> bytes:
    """Construit le message de contrôle END avec CRC32 pour vérification d'intégrité."""
    crc = zlib.crc32(wav_bytes) & 0xFFFFFFFF
    return f"END:{total_chunks}:{crc:08x}".encode("utf-8")


def pack_audio_chunk(seq_index: int, payload: bytes) -> bytes:
    """Préfixe un morceau audio avec son numéro de séquence (uint16 big-endian)."""
    return HEADER_STRUCT.pack(seq_index) + payload


def unpack_audio_chunk(packet: bytes) -> tuple[int, bytes]:
    """Extrait le numéro de séquence et les octets audio d'un paquet reçu."""
    if len(packet) < HEADER_STRUCT.size:
        raise ValueError(f"Paquet audio trop court ({len(packet)} octets).")
    (seq_index,) = HEADER_STRUCT.unpack(packet[: HEADER_STRUCT.size])
    return seq_index, packet[HEADER_STRUCT.size :]


def iter_audio_packets(wav_bytes: bytes, chunk_size: int = DEFAULT_CHUNK_PAYLOAD_BYTES):
    """Découpe un flux WAV en paquets BLE numérotés."""
    for seq_index, offset in enumerate(range(0, len(wav_bytes), chunk_size)):
        yield seq_index, pack_audio_chunk(seq_index, wav_bytes[offset : offset + chunk_size])
