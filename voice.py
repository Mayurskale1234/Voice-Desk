"""Offline utterance recording with silence endpoints and cached Whisper loading."""
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Voice:
    def __init__(self, config, audio_lock):
        self.config = config
        self.audio_lock = audio_lock
        self.model_lock = threading.Lock()
        self.model = None
        self.level = 0.0  # Loudness right now, for the meter. Zero when not recording.

    def load(self):
        with self.model_lock:
            if self.model is not None:
                return
            from faster_whisper import WhisperModel
            name = self.config.get('whisper_model', 'base.en')
            errors = []
            # Prefer project cache, then reuse any existing default Hugging Face cache.
            for folder in [str(ROOT / 'models'), None]:
                try:
                    self.model = WhisperModel(name, device='cpu', compute_type='int8',
                        download_root=folder, local_files_only=True)
                    return
                except Exception as exc:
                    errors.append(str(exc))
            raise RuntimeError('Cannot load cached speech model. Run download_voice_model.py once online. '
                               + errors[-1])

    def record(self, stop_event, status=None):
        try:
            return self._record(stop_event, status)
        finally:
            self.level = 0.0

    def _record(self, stop_event, status):
        import numpy as np
        import sounddevice as sd
        device = self.config.get('microphone_device')
        rate = int(sd.query_devices(device, 'input')['default_samplerate'])
        size = max(1, int(rate * 0.03))
        threshold = float(self.config.get('voice_threshold', 0.012))
        maximum = max(3, min(30, float(self.config.get('max_utterance_seconds', 12))))
        with self.audio_lock:
            if stop_event.is_set():
                return None
            if status:
                status('Listening now. Say one command, then pause.')
            chunks, lead = [], []
            voiced = False
            silent = 0
            started = time.monotonic()
            speech_start = None
            with sd.InputStream(samplerate=rate, channels=1, dtype='float32', device=device,
                                blocksize=size) as stream:
                while not stop_event.is_set():
                    block, overflow = stream.read(size)
                    if overflow:
                        raise RuntimeError('Microphone overflow. Close heavy apps and try again.')
                    block = block[:, 0].copy()
                    self.level = float(np.sqrt(np.mean(block * block)))
                    active = self.level >= threshold
                    if not voiced:
                        lead.append(block)
                        lead = lead[-10:]
                        if active:
                            voiced, speech_start = True, time.monotonic()
                            chunks.extend(lead)
                        elif time.monotonic() - started >= 8:
                            return None
                    else:
                        chunks.append(block)
                        silent = 0 if active else silent + size/rate
                        if silent >= 0.8 or time.monotonic() - speech_start >= maximum:
                            break
            if not chunks or stop_event.is_set():
                return None
            audio = np.concatenate(chunks).astype('float32')
        if rate != 16000:
            # Linear resampling keeps the dependency set small for speech commands.
            length = max(1, round(len(audio) * 16000 / rate))
            audio = np.interp(np.arange(length) * rate / 16000,
                              np.arange(len(audio)), audio).astype('float32')
        return audio

    def transcribe(self, audio):
        if audio is None:
            return ''
        self.load()
        with self.model_lock:
            segments, _ = self.model.transcribe(audio, language='en', vad_filter=True,
                beam_size=5, condition_on_previous_text=False)
            return ' '.join(s.text.strip() for s in segments).strip()
