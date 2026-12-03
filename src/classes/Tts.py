import os
import soundfile as sf

from config import ROOT_DIR, get_tts_voice, get_tts_engine, get_kokoro_voice, get_kokoro_speed

KITTEN_MODEL = "KittenML/kitten-tts-mini-0.8"
KITTEN_SAMPLE_RATE = 24000

# Kokoro (tts_engine = "kokoro"): a more natural local voice. Needs
# `pip install kokoro-onnx` and the two model files in models/kokoro/, see
# docs/Configuration.md.
KOKORO_DIR = os.path.join(ROOT_DIR, "models", "kokoro")
KOKORO_MODEL = os.path.join(KOKORO_DIR, "kokoro-v1.0.onnx")
KOKORO_VOICES = os.path.join(KOKORO_DIR, "voices-v1.0.bin")


class TTS:
    def __init__(self) -> None:
        self._engine = get_tts_engine()
        if self._engine == "kokoro":
            from kokoro_onnx import Kokoro

            missing = [p for p in (KOKORO_MODEL, KOKORO_VOICES) if not os.path.exists(p)]
            if missing:
                raise FileNotFoundError(
                    "Kokoro model files not found: " + ", ".join(missing)
                    + ". Download them or set tts_engine to \"kitten\"."
                )
            self._model = Kokoro(KOKORO_MODEL, KOKORO_VOICES)
            self._voice = get_kokoro_voice()
        else:
            from kittentts import KittenTTS as KittenModel

            self._model = KittenModel(KITTEN_MODEL)
            self._voice = get_tts_voice()

    def synthesize(self, text, output_file=os.path.join(ROOT_DIR, ".mp", "audio.wav")):
        if self._engine == "kokoro":
            audio, sample_rate = self._model.create(
                text, voice=self._voice, speed=get_kokoro_speed(), lang="en-us"
            )
            sf.write(output_file, audio, sample_rate)
            return output_file

        audio = self._model.generate(text, voice=self._voice)
        sf.write(output_file, audio, KITTEN_SAMPLE_RATE)
        return output_file
