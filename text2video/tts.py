"""Text-to-speech engines.

kokoro : Kokoro-82M (ONNX), natural voice, fully offline. Needs models/kokoro-v1.0.onnx + voices-v1.0.bin
say    : macOS built-in `say` command (no download needed, robotic but works everywhere on a Mac)
silent : no voice, timing estimated from word count (for testing)
"""
import os
import platform
import shutil
import subprocess
import tempfile
import numpy as np
import soundfile as sf

SR = 44100
KOKORO_VOICES = {
    "af_heart": "US female (warm)", "af_bella": "US female", "af_nicole": "US female (soft)", "am_michael": "US male",
    "am_adam": "US male (deep)", "am_fenrir": "US male", "bf_emma": "UK female", "bm_george": "UK male",
    "hf_alpha": "Hindi female", "hm_omega": "Hindi male",
}


def _resample(x, sr_in, sr_out=SR):
    if sr_in == sr_out:
        return x.astype(np.float32)
    n = int(len(x) * sr_out / sr_in)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


class TTS:
    def __init__(self, engine="auto", voice="af_heart", lang="en-us", speed=1.0, models_dir="models", say_voice=None):
        self.voice, self.lang, self.speed = voice, lang, speed
        self.models_dir = models_dir
        self.say_voice = say_voice
        self._kokoro = None
        onnx = os.path.join(models_dir, "kokoro-v1.0.onnx")
        voices = os.path.join(models_dir, "voices-v1.0.bin")
        if engine == "auto":
            if os.path.exists(onnx) and os.path.exists(voices):
                engine = "kokoro"
            elif platform.system() == "Darwin" and shutil.which("say"):
                engine = "say"
            else:
                raise RuntimeError("No TTS available: run `python download_models.py` to get the Kokoro voice model.")
        self.engine = engine
        if engine == "kokoro":
            from kokoro_onnx import Kokoro
            if not (os.path.exists(onnx) and os.path.exists(voices)):
                raise RuntimeError(f"Kokoro model files not found in {models_dir}/. Run: python download_models.py")
            self._kokoro = Kokoro(onnx, voices)

    def synth(self, text):
        """Returns mono float32 audio at 44.1 kHz."""
        text = " ".join(str(text).split())
        if not text:
            return np.zeros(int(0.5 * SR), np.float32)
        if self.engine == "kokoro":
            audio, sr = self._kokoro.create(text, voice=self.voice, speed=self.speed, lang=self.lang)
            return _resample(np.asarray(audio, np.float32), sr)
        if self.engine == "say":
            with tempfile.TemporaryDirectory() as d:
                aiff, wav = os.path.join(d, "a.aiff"), os.path.join(d, "a.wav")
                cmd = ["say", "-o", aiff]
                if self.say_voice:
                    cmd += ["-v", self.say_voice]
                cmd += ["-r", str(int(185 * self.speed)), text]
                subprocess.run(cmd, check=True)
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", aiff, "-ac", "1", "-ar", str(SR), wav], check=True)
                audio, _ = sf.read(wav, dtype="float32")
                return audio
        # silent
        return np.zeros(int(SR * max(1.5, len(text.split()) / 2.6)), np.float32)
