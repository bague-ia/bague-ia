"""Simulateur BLE GATT natif Windows (WinRT) de la bague connectée (/ring-simulator).

Émet un service BLE GATT (UUID 19B10000-E8F2-537E-4F6C-D104768A1214) via
Windows WinRT et diffuse un flux audio WAV 16 kHz mono de 7 secondes découpé
en paquets BLE lors de l'appui sur [ESPACE] (ou écriture 'TRIGGER' sur CONTROL).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import math
import sys
import uuid
from pathlib import Path
from typing import Any

from winrt.windows.devices.bluetooth import BluetoothAdapter
from winrt.windows.devices.bluetooth.genericattributeprofile import (
    GattCharacteristicProperties,
    GattLocalCharacteristic,
    GattLocalCharacteristicParameters,
    GattProtectionLevel,
    GattReadRequestedEventArgs,
    GattServiceProvider,
    GattServiceProviderAdvertisementStatus,
    GattServiceProviderAdvertisingParameters,
    GattWriteOption,
    GattWriteRequestedEventArgs,
)
from winrt.windows.devices.radios import RadioState
from winrt.windows.storage.streams import DataReader, DataWriter, IBuffer

from audio_source import DEFAULT_TTS_PHRASE, load_or_create_7s_wav, record_mic_7s
from protocol import (
    AUDIO_CHAR_UUID,
    CONTROL_CHAR_UUID,
    DEFAULT_CHUNK_PAYLOAD_BYTES,
    DEVICE_NAME,
    DURATION_SECONDS,
    SERVICE_UUID,
    STATUS_CHAR_UUID,
    encode_end_message,
    encode_start_message,
    iter_audio_packets,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("ring-simulator")


def _bytes_to_ibuffer(data: bytes) -> IBuffer:
    writer = DataWriter()
    writer.write_bytes(data)
    return writer.detach_buffer()


def _ibuffer_to_bytes(buf: IBuffer) -> bytes:
    reader = DataReader.from_buffer(buf)
    length = reader.unconsumed_buffer_length
    out = bytearray(length)
    if length > 0:
        reader.read_bytes(out)
    return bytes(out)


class RingSimulator:
    """Serveur BLE GATT Windows WinRT simulant la bague connectée."""

    def __init__(
        self,
        wav_path: Path | None,
        phrase: str,
        use_mic: bool,
        chunk_size: int,
        delay_ms: float,
    ) -> None:
        self.wav_path = wav_path
        self.phrase = phrase
        self.use_mic = use_mic
        self.chunk_size = chunk_size
        self.delay_s = max(0.002, delay_ms / 1000.0)

        self.loop: asyncio.AbstractEventLoop | None = None
        self.provider: GattServiceProvider | None = None
        self.audio_char: GattLocalCharacteristic | None = None
        self.status_char: GattLocalCharacteristic | None = None
        self.control_char: GattLocalCharacteristic | None = None

        self.latest_values: dict[str, bytes] = {
            AUDIO_CHAR_UUID: b"",
            STATUS_CHAR_UUID: b"IDLE",
            CONTROL_CHAR_UUID: b"",
        }
        self.trigger_event = asyncio.Event()
        self.stop_event = asyncio.Event()
        self.is_streaming = False

    async def _check_bluetooth_adapter(self) -> None:
        adapter = await BluetoothAdapter.get_default_async()
        if adapter is None:
            raise RuntimeError("Aucun adaptateur Bluetooth détecté sur ce PC.")
        radio = await adapter.get_radio_async()
        if radio is not None and radio.state != RadioState.ON:
            raise RuntimeError(
                f"La radio Bluetooth Windows n'est pas activée (état={radio.state}). "
                "Activez le Bluetooth dans les paramètres Windows."
            )
        if not adapter.is_low_energy_supported or not adapter.is_peripheral_role_supported:
            raise RuntimeError(
                "Cette carte Bluetooth ne supporte pas le rôle BLE Peripheral sous Windows."
            )

    async def _create_characteristic(
        self,
        char_uuid: str,
        props: GattCharacteristicProperties,
        read_level: GattProtectionLevel = GattProtectionLevel.PLAIN,
        write_level: GattProtectionLevel = GattProtectionLevel.PLAIN,
        description: str = "",
    ) -> GattLocalCharacteristic:
        assert self.provider is not None
        params = GattLocalCharacteristicParameters()
        params.characteristic_properties = props
        params.read_protection_level = read_level
        params.write_protection_level = write_level
        if description:
            params.user_description = description

        result = await self.provider.service.create_characteristic_async(
            uuid.UUID(char_uuid), params
        )
        if result.error != 0 or result.characteristic is None:
            raise RuntimeError(
                f"Impossible de créer la caractéristique {char_uuid} (code={result.error})."
            )
        return result.characteristic

    def _on_read_requested(
        self, sender: GattLocalCharacteristic, args: GattReadRequestedEventArgs
    ) -> None:
        deferral = args.get_deferral()
        char_uuid = str(sender.uuid).upper()
        payload = self.latest_values.get(char_uuid, b"")

        async def _respond() -> None:
            try:
                req = await args.get_request_async()
                req.respond_with_value(_bytes_to_ibuffer(payload))
            except Exception as exc:
                logger.debug("Erreur réponse READ %s : %s", char_uuid, exc)
            finally:
                deferral.complete()

        if self.loop is not None:
            asyncio.run_coroutine_threadsafe(_respond(), self.loop)
        else:
            deferral.complete()

    def _on_write_requested(
        self, sender: GattLocalCharacteristic, args: GattWriteRequestedEventArgs
    ) -> None:
        deferral = args.get_deferral()

        async def _handle() -> None:
            try:
                req = await args.get_request_async()
                raw = _ibuffer_to_bytes(req.value)
                cmd = raw.decode("utf-8", errors="ignore").strip().upper()
                logger.info("Commande BLE reçue sur CONTROL : %r", cmd)
                if req.option == GattWriteOption.WRITE_WITH_RESPONSE:
                    req.respond()
                if cmd == "TRIGGER":
                    self.trigger_event.set()
            except Exception as exc:
                logger.debug("Erreur réponse WRITE CONTROL : %s", exc)
            finally:
                deferral.complete()

        if self.loop is not None:
            asyncio.run_coroutine_threadsafe(_handle(), self.loop)
        else:
            deferral.complete()

    def _on_subscribed_changed(self, sender: GattLocalCharacteristic, _args: Any) -> None:
        count = len(sender.subscribed_clients)
        logger.info("Clients abonnés à %s : %d", str(sender.uuid).upper(), count)

    def _on_adv_status_changed(self, _sender: GattServiceProvider, args: Any) -> None:
        logger.info("Statut publicité BLE : %s (err=%s)", args.status, args.error)

    async def _notify(self, char: GattLocalCharacteristic | None, char_uuid: str, payload: bytes) -> None:
        self.latest_values[char_uuid] = payload
        if char is None or not char.subscribed_clients:
            return
        await char.notify_value_async(_bytes_to_ibuffer(payload))

    async def stream_audio_once(self) -> None:
        """Prépare ou capture 7s d'audio et les diffuse via notifications BLE."""
        if self.is_streaming:
            logger.warning("Diffusion déjà en cours, appui ignoré.")
            return

        self.is_streaming = True
        try:
            await self._notify(self.status_char, STATUS_CHAR_UUID, b"RECORDING")
            if self.use_mic:
                logger.info("Enregistrement micro pendant %d secondes...", DURATION_SECONDS)
                wav_bytes = await asyncio.to_thread(record_mic_7s)
                source_desc = "microphone PC (7s)"
            else:
                wav_bytes, source_desc = await asyncio.to_thread(
                    load_or_create_7s_wav, self.wav_path, self.phrase
                )
                logger.info(
                    "Capture %ds prête (source : %s, %d octets).",
                    DURATION_SECONDS,
                    source_desc,
                    len(wav_bytes),
                )

            total_chunks = math.ceil(len(wav_bytes) / self.chunk_size)
            start_msg = encode_start_message(len(wav_bytes))
            await self._notify(self.status_char, STATUS_CHAR_UUID, start_msg)
            logger.info("Début transfert BLE : %s (%d paquets)", start_msg.decode(), total_chunks)

            await asyncio.sleep(0.05)

            for seq_index, packet in iter_audio_packets(wav_bytes, self.chunk_size):
                await self._notify(self.audio_char, AUDIO_CHAR_UUID, packet)
                if (seq_index + 1) % 250 == 0 or seq_index + 1 == total_chunks:
                    pct = int(((seq_index + 1) / total_chunks) * 100)
                    logger.info(
                        "Progression BLE : %d/%d paquets (%d%%)",
                        seq_index + 1,
                        total_chunks,
                        pct,
                    )
                await asyncio.sleep(self.delay_s)

            end_msg = encode_end_message(total_chunks, wav_bytes)
            await self._notify(self.status_char, STATUS_CHAR_UUID, end_msg)
            logger.info("Transfert terminé : %s", end_msg.decode())
            await asyncio.sleep(0.1)
            await self._notify(self.status_char, STATUS_CHAR_UUID, b"IDLE")
        except Exception as exc:
            logger.exception("Erreur pendant la diffusion audio : %s", exc)
            await self._notify(
                self.status_char,
                STATUS_CHAR_UUID,
                f"ERROR:{exc}".encode("utf-8")[:180],
            )
        finally:
            self.is_streaming = False

    async def keyboard_watcher(self) -> None:
        """Surveille l'appui sur la barre d'espace [ESPACE] ou [Q] dans le terminal."""
        if sys.platform == "win32":
            import msvcrt

            while not self.stop_event.is_set():
                if msvcrt.kbhit():
                    key = msvcrt.getch()
                    if key == b" ":
                        logger.info("[ESPACE] détecté -> Déclenchement de l'envoi audio 7s !")
                        self.trigger_event.set()
                    elif key in (b"q", b"Q", b"\x03"):
                        logger.info("Arrêt demandé par l'utilisateur.")
                        self.stop_event.set()
                        break
                await asyncio.sleep(0.05)
        else:
            while not self.stop_event.is_set():
                line = await asyncio.to_thread(sys.stdin.readline)
                if not line:
                    await asyncio.sleep(0.2)
                    continue
                if line.strip().lower() == "q":
                    self.stop_event.set()
                    break
                self.trigger_event.set()

    async def run(self, auto_exit_seconds: float | None = None) -> None:
        self.loop = asyncio.get_running_loop()
        await self._check_bluetooth_adapter()

        provider_result = await GattServiceProvider.create_async(uuid.UUID(SERVICE_UUID))
        if provider_result.error != 0 or provider_result.service_provider is None:
            raise RuntimeError(
                f"Échec création GattServiceProvider (code={provider_result.error})."
            )

        self.provider = provider_result.service_provider
        self.provider.add_advertisement_status_changed(self._on_adv_status_changed)

        self.audio_char = await self._create_characteristic(
            AUDIO_CHAR_UUID,
            GattCharacteristicProperties.READ | GattCharacteristicProperties.NOTIFY,
            description="Audio WAV 16kHz Mono Stream",
        )
        self.audio_char.add_read_requested(self._on_read_requested)
        self.audio_char.add_subscribed_clients_changed(self._on_subscribed_changed)

        self.status_char = await self._create_characteristic(
            STATUS_CHAR_UUID,
            GattCharacteristicProperties.READ | GattCharacteristicProperties.NOTIFY,
            description="Ring Status",
        )
        self.status_char.add_read_requested(self._on_read_requested)
        self.status_char.add_subscribed_clients_changed(self._on_subscribed_changed)

        self.control_char = await self._create_characteristic(
            CONTROL_CHAR_UUID,
            GattCharacteristicProperties.WRITE
            | GattCharacteristicProperties.WRITE_WITHOUT_RESPONSE,
            description="Remote Trigger",
        )
        self.control_char.add_write_requested(self._on_write_requested)

        if not self.use_mic:
            _, src = await asyncio.to_thread(load_or_create_7s_wav, self.wav_path, self.phrase)
            logger.info("Échantillon audio 7s prêt (%s).", src)

        adv_params = GattServiceProviderAdvertisingParameters()
        adv_params.is_discoverable = True
        adv_params.is_connectable = True
        self.provider.start_advertising(adv_params)

        await asyncio.sleep(0.5)
        status = self.provider.advertisement_status
        logger.info("Serveur BLE GATT '%s' prêt (statut=%s).", DEVICE_NAME, status)
        if status not in (
            GattServiceProviderAdvertisementStatus.STARTED,
            GattServiceProviderAdvertisementStatus.STARTED_WITHOUT_ALL_ADVERTISEMENT_DATA,
        ):
            logger.warning("La publicité BLE n'est pas à STARTED (statut=%s).", status)

        logger.info("Service UUID : %s", SERVICE_UUID)
        logger.info("Appuyez sur [ESPACE] pour diffuser 7s d'audio, ou [Q] pour quitter.")

        watcher_task = asyncio.create_task(self.keyboard_watcher())
        if auto_exit_seconds is not None:
            async def _auto_stop() -> None:
                await asyncio.sleep(auto_exit_seconds)
                self.stop_event.set()
            asyncio.create_task(_auto_stop())

        try:
            while not self.stop_event.is_set():
                trigger_task = asyncio.create_task(self.trigger_event.wait())
                stop_task = asyncio.create_task(self.stop_event.wait())
                done, pending = await asyncio.wait(
                    {trigger_task, stop_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in pending:
                    task.cancel()

                if self.stop_event.is_set():
                    break

                if trigger_task in done:
                    self.trigger_event.clear()
                    await self.stream_audio_once()
        finally:
            watcher_task.cancel()
            if self.provider is not None:
                self.provider.stop_advertising()
            logger.info("Serveur BLE arrêté proprement.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulateur BLE GATT de la bague (/ring-simulator)")
    parser.add_argument("--wav", type=Path, default=None, help="Chemin vers un fichier .wav à diffuser.")
    parser.add_argument("--phrase", type=str, default=DEFAULT_TTS_PHRASE, help="Phrase TTS Windows si aucun WAV fourni.")
    parser.add_argument("--mic", action="store_true", help="Enregistrer 7s depuis le microphone PC (nécessite sounddevice).")
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_PAYLOAD_BYTES, help="Octets audio par paquet BLE (défaut: 180).")
    parser.add_argument("--delay-ms", type=float, default=10.0, help="Pause entre paquets BLE en ms (défaut: 10).")
    parser.add_argument("--smoke-test", action="store_true", help="Démarre le serveur BLE 2s puis quitte proprement (vérification).")
    args = parser.parse_args()

    sim = RingSimulator(
        wav_path=args.wav,
        phrase=args.phrase,
        use_mic=args.mic,
        chunk_size=args.chunk_size,
        delay_ms=args.delay_ms,
    )
    try:
        asyncio.run(sim.run(auto_exit_seconds=2.0 if args.smoke_test else None))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
