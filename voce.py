"""Text-to-speech of the move comments, desktop only.

Kept out of GameState so that the game logic does not need pyttsx3 nor a
speech thread (the web version runs GameState in the browser). Importing
this module starts the TTS worker and connects it to GameState: when a move
already present in the PGN is replayed, its comment is read aloud, exactly
as before the split.
"""
import sys
import threading
import queue
import pyttsx3
from move_speech import expand_moves_for_speech
from GameState import GameState


class Voce:
    """Asynchronous TTS.

    Architecture: a single persistent worker thread owns the pyttsx3 engine
    and consumes a queue of requests. The voice is selected ONCE by the worker
    (not by the main thread). This avoids the SAPI5 apartment-threading problem
    on Windows: a `setProperty('voice', ...)` executed on a COM thread
    different from the one that runs `say()` is silently ignored, causing the
    reading to fall back to the system default voice (e.g. Italian if that is
    what the system is set to).
    """

    def __init__(self, lang_prefix="en"):
        self._lang_prefix = lang_prefix
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._engine = None  # created in the worker
        self._voice_id = None  # populated by _apply_voice
        self._engine_ready = threading.Event()
        self._worker_thread = threading.Thread(
            target=self._worker, name="TTSWorker", daemon=True
        )
        self._worker_thread.start()
        # We briefly wait for initialization, so the first leggi() does not
        # start before the engine and voice are ready.
        self._engine_ready.wait(timeout=3.0)

    def _find_target_voice_id(self, voices):
        """Returns the voice.id to set, or None if no English voice was found.
        Precedence order identical to `_select_voice`."""
        try:
            from config import config as _cfg
            target = (getattr(_cfg, 'tts_voice', '') or '').strip().lower()
        except Exception:
            target = ''
        if target:
            for v in voices:
                hay = ((v.name or '') + ' ' + (v.id or '')).lower()
                if target in hay:
                    return v.id, f"config '{target}'"
        name_hints = ('english', 'en-', 'en_', 'zira', 'david', 'mark', 'hazel',
                      'eva', 'james', 'susan')
        for v in voices:
            name_l = (v.name or '').lower()
            if any(h in name_l for h in name_hints):
                return v.id, "name-hint"
        for v in voices:
            try:
                for lang in (v.languages or []):
                    if isinstance(lang, bytes):
                        lang = lang.decode('utf-8', errors='replace')
                    if self._lang_prefix in str(lang).lower():
                        return v.id, "lang-prefix"
            except Exception:
                continue
        return None, None

    def _apply_rate_from_config(self):
        """Sets the rate of the TTS engine.

        On Windows we use the SAPI5 driver directly; on other systems we let
        the pyttsx3 driver handle the property.
        """
        try:
            from config import config as _cfg
            wpm = int(getattr(_cfg, 'tts_rate', 150) or 150)
        except Exception:
            wpm = 150
        if sys.platform != 'win32':
            try:
                self._engine.setProperty('rate', wpm)
            except Exception:
                pass
            return
        # Conversion wpm -> SAPI5 rate (-10..+10). 200 wpm = 0 (Windows default).
        if wpm < 100:
            sapi_rate = -10
        elif wpm > 350:
            sapi_rate = 10
        else:
            sapi_rate = int(round((wpm - 200) / 15))
        driver = getattr(getattr(self._engine, 'proxy', None), '_driver', None)
        sapi = getattr(driver, '_tts', None)
        if sapi is None:
            return
        try:
            sapi.Rate = sapi_rate
        except Exception as e:
            print(f"TTS apply rate failed: {e}")

    def _apply_voice(self, voice_id, source):
        """Sets the voice of the TTS engine."""
        if sys.platform != 'win32':
            try:
                self._engine.setProperty('voice', voice_id)
                self._voice_id = voice_id
                return True
            except Exception as e:
                print(f"TTS apply voice failed: {e}")
                return False

        # Canonical path to SAPI5 in modern pyttsx3
        driver = getattr(getattr(self._engine, 'proxy', None), '_driver', None)
        sapi = getattr(driver, '_tts', None)
        if sapi is None:
            print("TTS: SAPI5 driver not found (unexpected pyttsx3 version)")
            return False
        try:
            voices = sapi.GetVoices()
            n = voices.Count
            for i in range(n):
                token = voices.Item(i)
                if token.Id == voice_id:
                    sapi.Voice = token
                    self._voice_id = voice_id
                    # Direct verification on the COM object
                    actual = sapi.Voice.Id if sapi.Voice else None                   
                    return actual == voice_id
        except Exception as e:
            print(f"TTS apply voice failed: {e}")
        return False

    def _select_voice(self):
        """Chooses and applies an English voice; prints diagnostics at startup."""
        try:
            voices = list(self._engine.getProperty('voices'))
        except Exception as e:
            print(f"TTS: cannot list voices: {e}")
            return
        
        voice_id, source = self._find_target_voice_id(voices)
        if voice_id is None:
            print(f"TTS: no voice '{self._lang_prefix}' found, OS default")
            return
        ok = self._apply_voice(voice_id, source)

    def _worker(self):
        try:
            self._engine = pyttsx3.init()
            self._engine.setProperty('volume', 1.0)
            self._select_voice()
            self._apply_rate_from_config()
        except Exception as e:
            print(f"TTS init failed: {e}")
            self._engine_ready.set()
            return
        self._engine_ready.set()

        while True:
            text = self._queue.get()
            if text is None:  # sentinel (unused today: thread is a daemon)
                break
            try:
                # On Windows some pyttsx3 SAPI5 versions lose the setting
                # between consecutive say() calls and revert to the default.
                if sys.platform == 'win32' and self._voice_id is not None:
                    try:
                        driver = getattr(getattr(self._engine, 'proxy', None),
                                         '_driver', None)
                        sapi = getattr(driver, '_tts', None)
                        if sapi is not None:
                            voices = sapi.GetVoices()
                            for i in range(voices.Count):
                                token = voices.Item(i)
                                if token.Id == self._voice_id:
                                    sapi.Voice = token
                                    break
                    except Exception:
                        pass
                self._engine.say(text)
                self._engine.runAndWait()
            except Exception as e:
                # Typically "run loop already started" if stop() arrives
                # while say() is queued: no-op.
                print(f"TTS warning: {e}")

    def leggi(self, testo: str):
        """Queues a text to read; any reading in progress is interrupted.
        Returns immediately (does not block)."""
        if self._engine is None:
            return
        self._drain_queue()
        self._engine_stop_safe()
        testo = testo.replace("0-0-0", "long castle").replace("0-0", "castle")
        self._queue.put(testo)

    def stop(self):
        """Interrupts the TTS reading in progress (no-op if none is in progress)."""
        self._drain_queue()
        self._engine_stop_safe()

    def refresh_rate(self):
        """Re-applies the rate from the current `config.tts_rate`. To be called
        after an onchange of the TTS speed slider in the Setup menu."""
        if self._engine is None:
            return
        self._apply_rate_from_config()

    def _drain_queue(self):
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass

    def _engine_stop_safe(self):
        if self._engine is None:
            return
        try:
            self._engine.stop()
        except Exception:
            pass


voce = Voce()


def leggi_commento(comment: str):
    """Reads a PGN comment aloud, move notation expanded into words."""
    voce.leggi(expand_moves_for_speech(comment))


GameState.comment_listener = leggi_commento
