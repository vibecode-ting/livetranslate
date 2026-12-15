"""Windows WASAPI loopback + microphone capture, resampling, and adaptive VAD."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import io
import math
import queue
import threading
import time
import wave

import numpy as np
from PyQt6.QtCore import QObject, pyqtSignal

from app.models import AudioConfig, AudioDeviceInfo

TARGET_SAMPLE_RATE = 16000


def resample_to_16k_mono(
    raw_bytes: bytes,
    channels: int,
    sample_rate: int,
    is_float32: bool = False,
) -> np.ndarray:
    """Convert interleaved PCM bytes to 16 kHz mono float32 samples in [-1.0, 1.0]."""
    if not raw_bytes:
        return np.zeros(0, dtype=np.float32)

    channels = max(1, int(channels))
    sample_rate = max(1, int(sample_rate))

    if is_float32:
        data = np.frombuffer(raw_bytes, dtype=np.float32)
    else:
        data = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0

    if data.size == 0:
        return np.zeros(0, dtype=np.float32)

    if channels > 1:
        usable = (data.size // channels) * channels
        if usable == 0:
            return np.zeros(0, dtype=np.float32)
        mono = data[:usable].reshape(-1, channels).mean(axis=1)
    else:
        mono = data

    mono = np.nan_to_num(mono, nan=0.0, posinf=1.0, neginf=-1.0).astype(np.float32)

    if sample_rate == TARGET_SAMPLE_RATE or mono.size < 2:
        return mono

    out_len = max(1, int(round(mono.size * TARGET_SAMPLE_RATE / sample_rate)))
    x_old = np.linspace(0.0, 1.0, num=mono.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=out_len, endpoint=False)
    return np.interp(x_new, x_old, mono).astype(np.float32)


def float32_to_wav_bytes(
    samples: np.ndarray,
    sample_rate: int = TARGET_SAMPLE_RATE,
) -> bytes:
    """Encode mono float32 samples into a standard 16-bit PCM WAV byte buffer."""
    clipped = np.clip(samples, -1.0, 1.0)
    pcm16 = (clipped * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


@dataclass
class VADOutput:
    """Result returned by VADSegmenter on completed or dropped speech segments."""

    samples: np.ndarray | None
    duration_sec: float
    start_time: float
    dropped_reason: str = ""


class VADSegmenter:
    """Energy-based adaptive VAD with pre-roll, max-chunk split, and idle watchdog."""

    def __init__(
        self,
        sample_rate: int = TARGET_SAMPLE_RATE,
        vad_threshold: float = 0.015,
        silence_ms: int = 750,
        min_speech_ms: int = 350,
        max_chunk_ms: int = 7500,
        pre_roll_ms: int = 350,
    ) -> None:
        self.sample_rate = sample_rate
        self.vad_threshold = float(vad_threshold)
        self.silence_ms = int(silence_ms)
        self.min_speech_ms = int(min_speech_ms)
        self.max_chunk_ms = int(max_chunk_ms)
        self.pre_roll_ms = int(pre_roll_ms)

        self._pre_roll: deque[np.ndarray] = deque()
        self._pre_roll_samples = 0
        self._speech_chunks: list[np.ndarray] = []
        self._speech_energies: list[float] = []
        self._speech_total_samples = 0
        self._speaking = False
        self._silence_samples = 0
        self._last_sample_mono = 0.0
        self._last_frame_time: float | None = None
        self._segment_start_time: float = 0.0
        self._noise_floor = max(0.002, self.vad_threshold * 0.35)

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    def update_params(
        self,
        vad_threshold: float,
        silence_ms: int,
        min_speech_ms: int,
        max_chunk_ms: int,
    ) -> None:
        self.vad_threshold = float(vad_threshold)
        self.silence_ms = int(silence_ms)
        self.min_speech_ms = int(min_speech_ms)
        self.max_chunk_ms = int(max_chunk_ms)

    def _measure_energy(self, chunk: np.ndarray) -> float:
        if chunk.size == 0:
            return 0.0
        # Lightweight pre-emphasis removes DC offset / low-frequency hum
        prev = np.empty_like(chunk)
        prev[0] = self._last_sample_mono
        if chunk.size > 1:
            prev[1:] = chunk[:-1]
        self._last_sample_mono = float(chunk[-1])
        emph = chunk - 0.95 * prev
        return float(np.sqrt(np.mean(emph * emph)))

    def _push_pre_roll(self, chunk: np.ndarray) -> None:
        max_pre_samples = int(self.sample_rate * self.pre_roll_ms / 1000)
        self._pre_roll.append(chunk)
        self._pre_roll_samples += chunk.size
        while self._pre_roll_samples > max_pre_samples and len(self._pre_roll) > 1:
            dropped = self._pre_roll.popleft()
            self._pre_roll_samples -= dropped.size

    def _reset_speech(self) -> None:
        self._speech_chunks.clear()
        self._speech_energies.clear()
        self._speech_total_samples = 0
        self._silence_samples = 0
        self._speaking = False

    def _finalize_segment(self, chunks: list[np.ndarray], start_time: float) -> VADOutput:
        if not chunks:
            return VADOutput(None, 0.0, start_time)
        audio = np.concatenate(chunks)
        dur_ms = (audio.size / self.sample_rate) * 1000.0
        if dur_ms < self.min_speech_ms:
            return VADOutput(None, dur_ms / 1000.0, start_time, dropped_reason="too_short")
        return VADOutput(audio, dur_ms / 1000.0, start_time)

    def process(self, chunk: np.ndarray, now: float | None = None) -> tuple[list[VADOutput], float]:
        """Feed a 16 kHz mono float32 chunk; returns (completed segments, rms_energy)."""
        if now is None:
            now = time.monotonic()

        outputs: list[VADOutput] = []
        if chunk.size == 0:
            return outputs, 0.0

        self._last_frame_time = now
        energy = self._measure_energy(chunk)
        effective_thresh = min(
            max(self.vad_threshold, self._noise_floor * 2.5),
            max(self.vad_threshold * 3.0, 0.12),
        )
        is_speech = energy >= effective_thresh

        if not self._speaking:
            if is_speech:
                self._speaking = True
                pre_sec = self._pre_roll_samples / self.sample_rate
                chunk_sec = chunk.size / self.sample_rate
                self._segment_start_time = max(0.0, now - pre_sec - chunk_sec)
                for pre in self._pre_roll:
                    self._speech_chunks.append(pre)
                    self._speech_energies.append(0.0)
                    self._speech_total_samples += pre.size
                self._pre_roll.clear()
                self._pre_roll_samples = 0
                self._speech_chunks.append(chunk)
                self._speech_energies.append(energy)
                self._speech_total_samples += chunk.size
                self._silence_samples = 0
            else:
                # Slowly track quiet room/line noise floor
                self._noise_floor = 0.96 * self._noise_floor + 0.04 * min(energy, self.vad_threshold)
                self._push_pre_roll(chunk)
        else:
            self._speech_chunks.append(chunk)
            self._speech_energies.append(energy)
            self._speech_total_samples += chunk.size

            if is_speech:
                self._silence_samples = 0
            else:
                self._silence_samples += chunk.size

            silence_limit = int(self.sample_rate * self.silence_ms / 1000)
            max_samples = int(self.sample_rate * self.max_chunk_ms / 1000)

            if self._silence_samples >= silence_limit:
                # Trim excessive trailing silence while keeping ~200ms natural tail
                keep_tail = int(self.sample_rate * 0.2)
                excess = max(0, self._silence_samples - keep_tail)
                chunks_to_emit = list(self._speech_chunks)
                if excess > 0 and chunks_to_emit:
                    while excess > 0 and len(chunks_to_emit) > 1 and chunks_to_emit[-1].size <= excess:
                        excess -= chunks_to_emit.pop().size
                start_t = self._segment_start_time
                self._reset_speech()
                out = self._finalize_segment(chunks_to_emit, start_t)
                if out.samples is not None or out.dropped_reason:
                    outputs.append(out)
            elif self._speech_total_samples >= max_samples:
                outputs.extend(self._split_at_low_energy(now))

        return outputs, energy

    def _split_at_low_energy(self, now: float) -> list[VADOutput]:
        """Split long continuous speech near the quietest frame in the last ~1s."""
        min_samples = int(self.sample_rate * self.min_speech_ms / 1000)
        lookback_samples = int(self.sample_rate * 1.0)

        # Find earliest chunk index inside the last 1.0s window
        tail_samples = 0
        search_start = len(self._speech_chunks) - 1
        while search_start > 1 and tail_samples < lookback_samples:
            tail_samples += self._speech_chunks[search_start].size
            search_start -= 1

        head_samples = sum(c.size for c in self._speech_chunks[:search_start])
        best_idx = len(self._speech_chunks)
        best_energy = float("inf")

        acc = head_samples
        for idx in range(search_start, len(self._speech_chunks)):
            acc += self._speech_chunks[idx].size
            if acc >= min_samples and idx < len(self._speech_chunks) - 1:
                e = self._speech_energies[idx]
                if e < best_energy:
                    best_energy = e
                    best_idx = idx + 1

        emit_chunks = self._speech_chunks[:best_idx]
        keep_chunks = self._speech_chunks[best_idx:]
        keep_energies = self._speech_energies[best_idx:]
        start_t = self._segment_start_time

        out = self._finalize_segment(emit_chunks, start_t)
        if keep_chunks:
            self._speech_chunks = keep_chunks
            self._speech_energies = keep_energies
            self._speech_total_samples = sum(c.size for c in keep_chunks)
            self._segment_start_time = max(0.0, now - (self._speech_total_samples / self.sample_rate))
            self._silence_samples = 0
            self._speaking = True
        else:
            self._reset_speech()

        return [out] if (out.samples is not None or out.dropped_reason) else []

    def flush_if_idle(self, now: float | None = None) -> VADOutput | None:
        """Flush buffered speech if PortAudio stopped delivering frames (WASAPI loopback pause)."""
        if not self._speaking or self._last_frame_time is None:
            return None
        if now is None:
            now = time.monotonic()
        elapsed_ms = (now - self._last_frame_time) * 1000.0
        if elapsed_ms >= self.silence_ms:
            return self.flush_now()
        return None

    def flush_now(self) -> VADOutput | None:
        """Force-flush any buffered speech immediately."""
        if not self._speaking:
            return None
        chunks = list(self._speech_chunks)
        start_t = self._segment_start_time
        self._reset_speech()
        out = self._finalize_segment(chunks, start_t)
        if out.samples is not None or out.dropped_reason:
            return out
        return None


class AudioDeviceManager:
    """Enumerates Windows WASAPI loopback speaker devices and microphones."""

    @staticmethod
    def list_devices() -> tuple[list[AudioDeviceInfo], list[AudioDeviceInfo]]:
        import pyaudiowpatch as pyaudio

        speakers: list[AudioDeviceInfo] = []
        mics: list[AudioDeviceInfo] = []

        p = pyaudio.PyAudio()
        try:
            default_loopback_idx: int | None = None
            try:
                default_lb = p.get_default_wasapi_loopback()
                default_loopback_idx = int(default_lb["index"])
            except Exception:
                default_loopback_idx = None

            try:
                for dev in p.get_loopback_device_info_generator():
                    idx = int(dev["index"])
                    speakers.append(
                        AudioDeviceInfo(
                            index=idx,
                            name=str(dev.get("name", f"Speaker {idx}")),
                            is_loopback=True,
                            sample_rate=int(dev.get("defaultSampleRate", 48000)),
                            channels=max(1, int(dev.get("maxInputChannels", 2))),
                            is_default=(idx == default_loopback_idx),
                        )
                    )
            except Exception:
                pass

            default_mic_idx: int | None = None
            wasapi_idx: int | None = None
            try:
                wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
                wasapi_idx = int(wasapi_info["index"])
                default_in = int(wasapi_info.get("defaultInputDevice", -1))
                if default_in >= 0:
                    default_mic_idx = default_in
            except Exception:
                wasapi_idx = None

            if default_mic_idx is None:
                try:
                    default_mic_idx = int(p.get_default_input_device_info()["index"])
                except Exception:
                    default_mic_idx = None

            # Prefer WASAPI input devices for clean untruncated names
            for host_filter in (wasapi_idx, None):
                for idx in range(p.get_device_count()):
                    try:
                        dev = p.get_device_info_by_index(idx)
                    except Exception:
                        continue
                    if dev.get("isLoopbackDevice", False):
                        continue
                    if int(dev.get("maxInputChannels", 0)) <= 0:
                        continue
                    if host_filter is not None and int(dev.get("hostApi", -1)) != host_filter:
                        continue
                    mics.append(
                        AudioDeviceInfo(
                            index=idx,
                            name=str(dev.get("name", f"Microphone {idx}")),
                            is_loopback=False,
                            sample_rate=int(dev.get("defaultSampleRate", 48000)),
                            channels=max(1, int(dev.get("maxInputChannels", 1))),
                            is_default=(idx == default_mic_idx),
                        )
                    )
                if mics:
                    break
        finally:
            p.terminate()

        return speakers, mics


class _CaptureStreamHandle:
    """Holds an active PyAudio stream, queue, and VAD state for one source."""

    def __init__(
        self,
        source: str,
        device: AudioDeviceInfo,
        stream: object,
        sample_rate: int,
        channels: int,
        is_float32: bool,
        vad: VADSegmenter,
    ) -> None:
        self.source = source
        self.device = device
        self.stream = stream
        self.sample_rate = sample_rate
        self.channels = channels
        self.is_float32 = is_float32
        self.vad = vad
        self.queue: queue.SimpleQueue[tuple[bytes, float]] = queue.SimpleQueue()
        self.last_level_emit = 0.0
        self.last_speaking = False


class AudioCaptureController(QObject):
    """Coordinates non-blocking speaker loopback & microphone capture streams."""

    level_updated = pyqtSignal(str, float)
    speech_state_changed = pyqtSignal(str, bool)
    segment_ready = pyqtSignal(str, bytes, float, float)
    diagnostic = pyqtSignal(str, str, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._pa: object | None = None
        self._handles: dict[str, _CaptureStreamHandle] = {}
        self._running = False
        self._paused = False
        self._session_start_mono = 0.0
        self._worker: threading.Thread | None = None
        self._audio_config = AudioConfig()

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_paused(self) -> bool:
        return self._paused

    def start(self, audio_config: AudioConfig, session_start_monotonic: float) -> bool:
        """Open configured capture streams and start the VAD consumer worker."""
        self.stop()

        if not audio_config.capture_speaker and not audio_config.capture_mic:
            self.error_occurred.emit("Enable Speaker audio and/or Microphone before starting.")
            return False

        import pyaudiowpatch as pyaudio

        self._audio_config = audio_config
        self._session_start_mono = session_start_monotonic
        self._paused = False

        speakers, mics = AudioDeviceManager.list_devices()
        pa = pyaudio.PyAudio()
        opened: dict[str, _CaptureStreamHandle] = {}
        errors: list[str] = []

        try:
            if audio_config.capture_speaker:
                dev = self._pick_device(speakers, audio_config.speaker_device_name)
                if dev is None:
                    errors.append("No WASAPI speaker loopback device found.")
                else:
                    try:
                        opened["speaker"] = self._open_stream(pa, "speaker", dev, audio_config)
                    except Exception as exc:
                        errors.append(f"Speaker loopback error ({dev.name}): {exc}")

            if audio_config.capture_mic:
                dev = self._pick_device(mics, audio_config.mic_device_name)
                if dev is None:
                    errors.append("No microphone input device found.")
                else:
                    try:
                        opened["mic"] = self._open_stream(pa, "mic", dev, audio_config)
                    except Exception as exc:
                        errors.append(f"Microphone error ({dev.name}): {exc}")

            if not opened:
                pa.terminate()
                self.error_occurred.emit("\n".join(errors) or "Could not open any audio device.")
                return False

            for err in errors:
                self.diagnostic.emit("audio", "warning", err)

            with self._lock:
                self._pa = pa
                self._handles = opened
                self._running = True

            for src, handle in opened.items():
                fmt = "float32" if handle.is_float32 else "int16"
                self.diagnostic.emit(
                    src,
                    "info",
                    f"Opened {handle.device.name} ({handle.sample_rate} Hz, {handle.channels} ch, {fmt})",
                )

            self._worker = threading.Thread(
                target=self._worker_loop,
                name="AudioVADWorker",
                daemon=True,
            )
            self._worker.start()
            return True
        except Exception as exc:
            for h in opened.values():
                try:
                    h.stream.stop_stream()
                    h.stream.close()
                except Exception:
                    pass
            try:
                pa.terminate()
            except Exception:
                pass
            self.error_occurred.emit(f"Failed to start audio capture: {exc}")
            return False

    def _pick_device(
        self,
        devices: list[AudioDeviceInfo],
        desired_name: str,
    ) -> AudioDeviceInfo | None:
        if not devices:
            return None
        if desired_name:
            for d in devices:
                if d.name == desired_name:
                    return d
            for d in devices:
                if desired_name.lower() in d.name.lower():
                    return d
        for d in devices:
            if d.is_default:
                return d
        return devices[0]

    def _open_stream(
        self,
        pa: object,
        source: str,
        dev: AudioDeviceInfo,
        cfg: AudioConfig,
    ) -> _CaptureStreamHandle:
        import pyaudiowpatch as pyaudio

        vad = VADSegmenter(
            sample_rate=TARGET_SAMPLE_RATE,
            vad_threshold=cfg.vad_threshold,
            silence_ms=cfg.silence_ms,
            min_speech_ms=cfg.min_speech_ms,
            max_chunk_ms=cfg.max_chunk_ms,
        )

        # Try native rate and channels (for mic prefer <=2 channels first, then native)
        channel_candidates = [dev.channels] if dev.is_loopback else list(
            dict.fromkeys([min(dev.channels, 2), dev.channels, 1])
        )
        format_candidates = [(pyaudio.paInt16, False), (pyaudio.paFloat32, True)]

        last_exc: Exception | None = None
        for ch in channel_candidates:
            for pa_fmt, is_f32 in format_candidates:
                q_ref: list[queue.SimpleQueue[tuple[bytes, float]]] = []

                def _make_callback(target_list: list[queue.SimpleQueue[tuple[bytes, float]]]):
                    def _cb(in_data, frame_count, time_info, status_flags):
                        if target_list and in_data:
                            target_list[0].put((in_data, time.monotonic()))
                        return (None, pyaudio.paContinue)

                    return _cb

                try:
                    frames_per_buf = max(256, int(dev.sample_rate * 0.03))
                    stream = pa.open(
                        format=pa_fmt,
                        channels=ch,
                        rate=dev.sample_rate,
                        input=True,
                        input_device_index=dev.index,
                        frames_per_buffer=frames_per_buf,
                        stream_callback=_make_callback(q_ref),
                        start=False,
                    )
                    handle = _CaptureStreamHandle(
                        source=source,
                        device=dev,
                        stream=stream,
                        sample_rate=dev.sample_rate,
                        channels=ch,
                        is_float32=is_f32,
                        vad=vad,
                    )
                    q_ref.append(handle.queue)
                    stream.start_stream()
                    return handle
                except Exception as exc:
                    last_exc = exc
                    continue

        raise RuntimeError(str(last_exc or "Unable to open audio stream"))

    def pause(self) -> None:
        if not self._running or self._paused:
            return
        self._paused = True
        with self._lock:
            handles = list(self._handles.values())
        for h in handles:
            out = h.vad.flush_now()
            if out is not None:
                self._emit_vad_output(h.source, out)
            if h.last_speaking:
                h.last_speaking = False
                self.speech_state_changed.emit(h.source, False)
            self.level_updated.emit(h.source, 0.0)

    def resume(self) -> None:
        if not self._running or not self._paused:
            return
        with self._lock:
            handles = list(self._handles.values())
        for h in handles:
            # Drain stale buffered audio accumulated while paused
            while not h.queue.empty():
                try:
                    h.queue.get_nowait()
                except queue.Empty:
                    break
        self._paused = False

    def update_vad_config(self, cfg: AudioConfig) -> None:
        self._audio_config = cfg
        with self._lock:
            handles = list(self._handles.values())
        for h in handles:
            h.vad.update_params(
                vad_threshold=cfg.vad_threshold,
                silence_ms=cfg.silence_ms,
                min_speech_ms=cfg.min_speech_ms,
                max_chunk_ms=cfg.max_chunk_ms,
            )

    def stop(self) -> None:
        self._running = False
        self._paused = False
        worker = self._worker
        self._worker = None
        if worker and worker.is_alive():
            worker.join(timeout=1.5)

        with self._lock:
            handles = list(self._handles.values())
            self._handles.clear()
            pa = self._pa
            self._pa = None

        for h in handles:
            try:
                out = h.vad.flush_now()
                if out is not None:
                    self._emit_vad_output(h.source, out)
            except Exception:
                pass
            try:
                h.stream.stop_stream()
            except Exception:
                pass
            try:
                h.stream.close()
            except Exception:
                pass
            self.level_updated.emit(h.source, 0.0)
            if h.last_speaking:
                self.speech_state_changed.emit(h.source, False)

        if pa is not None:
            try:
                pa.terminate()
            except Exception:
                pass

    def _emit_vad_output(self, source: str, out: VADOutput) -> None:
        if out.dropped_reason == "too_short":
            self.diagnostic.emit(
                source,
                "skipped_short",
                f"Ignored short sound ({out.duration_sec:.2f}s < min speech)",
            )
            return
        if out.samples is None or out.samples.size == 0:
            return
        wav_bytes = float32_to_wav_bytes(out.samples, TARGET_SAMPLE_RATE)
        session_ts = max(0.0, out.start_time - self._session_start_mono)
        self.segment_ready.emit(source, wav_bytes, out.duration_sec, session_ts)

    def _worker_loop(self) -> None:
        while self._running:
            with self._lock:
                handles = list(self._handles.values())

            if not handles:
                time.sleep(0.03)
                continue

            now = time.monotonic()
            for h in handles:
                drained = False
                latest_energy = 0.0
                while True:
                    try:
                        raw_bytes, ts = h.queue.get_nowait()
                    except queue.Empty:
                        break
                    if self._paused:
                        continue
                    drained = True
                    mono16k = resample_to_16k_mono(
                        raw_bytes,
                        channels=h.channels,
                        sample_rate=h.sample_rate,
                        is_float32=h.is_float32,
                    )
                    if mono16k.size == 0:
                        continue
                    outputs, energy = h.vad.process(mono16k, now=ts)
                    latest_energy = max(latest_energy, energy)
                    for out in outputs:
                        self._emit_vad_output(h.source, out)

                if not self._paused:
                    # Watchdog: WASAPI loopback stops firing callbacks when audio pauses
                    idle_out = h.vad.flush_if_idle(now=now)
                    if idle_out is not None:
                        self._emit_vad_output(h.source, idle_out)

                    if h.vad.is_speaking != h.last_speaking:
                        h.last_speaking = h.vad.is_speaking
                        self.speech_state_changed.emit(h.source, h.last_speaking)

                    if (now - h.last_level_emit) >= 0.05:
                        h.last_level_emit = now
                        # Logarithmic normalization so soft speech is clearly visible
                        if drained and latest_energy > 1e-6:
                            db = 20.0 * math.log10(min(1.0, latest_energy))
                            norm = max(0.0, min(1.0, (db + 55.0) / 50.0))
                        else:
                            norm = 0.0
                        self.level_updated.emit(h.source, norm)

            time.sleep(0.025)
