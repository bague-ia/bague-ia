"""Script de test pour /ring-simulator :
1. --protocol-only : vérifie sans matériel Bluetooth la génération du WAV 7s,
   le découpage en paquets BLE, la reconstruction et le CRC32.
2. Mode BLE réel (défaut) : scanne 'BagueIA-Ring' via bleak, s'abonne aux
   notifications GATT, envoie 'TRIGGER' (ou attend votre appui sur ESPACE),
   reconstitue 'received_7s.wav' et vérifie le CRC32.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import zlib
from pathlib import Path

from audio_source import load_or_create_7s_wav
from protocol import (
    AUDIO_CHAR_UUID,
    CONTROL_CHAR_UUID,
    DEVICE_NAME,
    EXPECTED_PCM_BYTES,
    SERVICE_UUID,
    STATUS_CHAR_UUID,
    encode_end_message,
    encode_start_message,
    iter_audio_packets,
    unpack_audio_chunk,
)

BASE_DIR = Path(__file__).resolve().parent


def run_protocol_self_test() -> int:
    """Valide hors-ligne la génération WAV 7s + framing BLE + CRC32."""
    wav_bytes, src_desc = load_or_create_7s_wav()
    expected_len = 44 + EXPECTED_PCM_BYTES
    assert len(wav_bytes) == expected_len, f"Taille attendue {expected_len}, reçu {len(wav_bytes)}"

    packets = list(iter_audio_packets(wav_bytes))
    start_msg = encode_start_message(len(wav_bytes)).decode()
    end_msg = encode_end_message(len(packets), wav_bytes).decode()

    reconstructed = bytearray()
    for expected_idx, (seq_idx, pkt) in enumerate(packets):
        parsed_idx, payload = unpack_audio_chunk(pkt)
        assert parsed_idx == expected_idx == seq_idx
        reconstructed.extend(payload)

    assert bytes(reconstructed) == wav_bytes, "Le flux reconstruit diffère de l'original !"
    crc_hex = f"{zlib.crc32(reconstructed) & 0xFFFFFFFF:08x}"
    assert end_msg.endswith(crc_hex)

    print("=" * 70)
    print("[OK] Auto-test protocole /ring-simulator réussi")
    print(f"Source audio 7s : {src_desc}")
    print(f"Taille WAV      : {len(wav_bytes)} octets (16 kHz, mono, 16-bit, 7s)")
    print(f"Paquets BLE     : {len(packets)} paquets")
    print(f"Trame START     : {start_msg}")
    print(f"Trame END       : {end_msg}")
    return 0


async def run_ble_client(trigger_remote: bool, timeout_s: float) -> int:
    """Se connecte en BLE à BagueIA-Ring via bleak et reçoit l'audio 7s."""
    from bleak import BleakClient, BleakScanner

    print(f"Recherche BLE de '{DEVICE_NAME}' (Service {SERVICE_UUID})...")
    device = await BleakScanner.find_device_by_filter(
        lambda d, ad: (d.name == DEVICE_NAME)
        or (SERVICE_UUID.lower() in [u.lower() for u in (ad.service_uuids or [])]),
        timeout=10.0,
    )
    if device is None:
        print(
            "[ERREUR] Simulateur BLE non trouvé.\n"
            "Vérifiez que simulator.py tourne et que le Bluetooth Windows est activé.\n"
            "Astuce : sous Windows, certaines cartes Bluetooth ne permettent pas à un PC "
            "de se connecter à son propre serveur BLE (dans ce cas, testez depuis votre iPhone "
            "avec l'app gratuite 'nRF Connect').",
            file=sys.stderr,
        )
        return 1

    print(f"Connecté à {device.name} ({device.address})...")
    chunks: dict[int, bytes] = {}
    transfer_done = asyncio.Event()
    expected_total_bytes: int | None = None
    expected_crc: str | None = None

    def on_status(_sender, data: bytearray) -> None:
        nonlocal expected_total_bytes, expected_crc
        msg = bytes(data).decode("utf-8", errors="ignore")
        print(f"[STATUS] {msg}")
        if msg.startswith("START:"):
            chunks.clear()
            parts = msg.split(":")
            expected_total_bytes = int(parts[1])
        elif msg.startswith("END:"):
            parts = msg.split(":")
            expected_crc = parts[2]
            transfer_done.set()

    def on_audio(_sender, data: bytearray) -> None:
        seq_idx, payload = unpack_audio_chunk(bytes(data))
        chunks[seq_idx] = payload

    async with BleakClient(device) as client:
        await client.start_notify(STATUS_CHAR_UUID, on_status)
        await client.start_notify(AUDIO_CHAR_UUID, on_audio)
        print("Abonné aux notifications BLE.")

        if trigger_remote:
            print("Envoi de la commande BLE 'TRIGGER'...")
            await client.write_gatt_char(CONTROL_CHAR_UUID, b"TRIGGER")
        else:
            print("En attente : appuyez sur [ESPACE] dans le terminal de simulator.py...")

        await asyncio.wait_for(transfer_done.wait(), timeout=timeout_s)

    ordered = bytearray()
    for idx in sorted(chunks):
        ordered.extend(chunks[idx])

    out_path = BASE_DIR / "received_7s.wav"
    out_path.write_bytes(bytes(ordered))
    actual_crc = f"{zlib.crc32(ordered) & 0xFFFFFFFF:08x}"

    print("=" * 70)
    print(f"Paquets reçus : {len(chunks)}")
    print(f"Octets reçus  : {len(ordered)} (attendu : {expected_total_bytes})")
    print(f"CRC32         : {actual_crc} (attendu : {expected_crc})")
    print(f"Fichier écrit : {out_path}")

    if expected_crc and actual_crc == expected_crc:
        print("[OK] Transfert BLE 100 % intègre !")
        return 0

    print("[ATTENTION] CRC ou taille différente (perte de paquet BLE).", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Test du simulateur BLE (/ring-simulator)")
    parser.add_argument(
        "--protocol-only",
        action="store_true",
        help="Teste uniquement la génération audio 7s et le protocole de paquets sans BLE.",
    )
    parser.add_argument(
        "--no-trigger",
        action="store_true",
        help="Ne pas envoyer TRIGGER par BLE (attendre l'appui sur [ESPACE] côté simulateur).",
    )
    parser.add_argument("--timeout", type=float, default=35.0, help="Timeout transfert BLE en secondes.")
    args = parser.parse_args()

    if args.protocol_only:
        return run_protocol_self_test()

    return asyncio.run(run_ble_client(trigger_remote=not args.no_trigger, timeout_s=args.timeout))


if __name__ == "__main__":
    raise SystemExit(main())
