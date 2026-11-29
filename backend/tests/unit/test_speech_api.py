"""Contrato STT por HTTP, sem executar o agente ou descarregar modelos."""

import io
import json
import os
import threading
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.main import app
from speech.contract import MAX_AUDIO_BYTES, SpeechInputError, SpeechNotReady
from speech.faster_whisper import transcribe
from tests.support.http_server import local_server


class SpeechApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = local_server(app)
        cls.base_url = cls.server.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.server.__exit__(None, None, None)

    def setUp(self):
        env = patch.dict(os.environ, {"CALL2CART_API_TOKEN": "test-local-token"})
        env.start()
        self.addCleanup(env.stop)
        self.transcriber = Mock(return_value="Procura leite meio-gordo.")
        mock = patch("api.routes.speech.transcribe", self.transcriber)
        mock.start()
        self.addCleanup(mock.stop)
        self.agent = patch("agents.codex.agent.AppServer")
        self.agent_mock = self.agent.start()
        self.addCleanup(self.agent.stop)

    def request(self, audio=b"example-audio", *, token="test-local-token", content_type="audio/mp4",
                path="/speech/transcribe"):
        request = Request(self.base_url + path, data=audio,
                          headers={"Content-Type": content_type, "Authorization": "Bearer " + token})
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def test_returns_draft_without_calling_agent(self):
        status, body = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(body, {"text": "Procura leite meio-gordo."})
        self.transcriber.assert_called_once_with(b"example-audio")
        self.agent_mock.assert_not_called()

    def test_parakeet_route_uses_its_own_transcriber(self):
        path = "/speech/transcribe/parakeet"
        with patch("api.routes.speech.transcribe_parakeet", return_value="Mostra leite.") as parakeet:
            self.assertEqual(self.request(path=path, token="invalid")[0], 401)
            parakeet.assert_not_called()
            self.assertEqual(self.request(path=path), (200, {"text": "Mostra leite."}))
            parakeet.assert_called_once_with(b"example-audio")
            parakeet.side_effect = SpeechNotReady("private-local-path")
            status, body = self.request(path=path)
            self.assertEqual(status, 503)
            self.assertIn("Parakeet", body["detail"]["message"])
            self.assertNotIn("private", json.dumps(body))
        self.transcriber.assert_not_called()
        self.agent_mock.assert_not_called()

    def test_invalid_token_never_transcribes(self):
        self.assertEqual(self.request(token="invalid")[0], 401)
        self.transcriber.assert_not_called()

    def test_empty_oversized_and_wrong_type_never_transcribe(self):
        for audio, content_type, status in [(b"", "audio/mp4", 422),
                                            (b"x" * (MAX_AUDIO_BYTES + 1), "audio/mp4", 413),
                                            (b"json", "application/json", 415)]:
            self.assertEqual(self.request(audio, content_type=content_type)[0], status)
        self.transcriber.assert_not_called()

    def test_input_error_and_model_not_ready(self):
        for error, status in [(SpeechInputError("Não foi detetada fala."), 422),
                              (SpeechNotReady("private-local-path"), 503),
                              (RuntimeError("private-traceback"), 502)]:
            self.transcriber.side_effect = error
            actual, body = self.request()
            self.assertEqual(actual, status)
            self.assertNotIn("private", json.dumps(body))
        self.transcriber.side_effect = None
        self.assertEqual(self.request()[0], 200)

    def test_concurrent_request_rejected_without_blocking_health(self):
        started, release = threading.Event(), threading.Event()

        def slow(_audio):
            started.set()
            release.wait(timeout=5)
            return "Leite."

        self.transcriber.side_effect = slow
        with ThreadPoolExecutor() as pool:
            first = pool.submit(self.request)
            try:
                self.assertTrue(started.wait(timeout=2))
                self.assertEqual(self.request(path="/speech/transcribe/parakeet")[0], 409)
                with urlopen(self.base_url + "/health", timeout=2) as response:
                    self.assertEqual(response.status, 200)
            finally:
                release.set()
            self.assertEqual(first.result()[0], 200)
        self.agent_mock.assert_not_called()


def silent_wav(seconds):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(16000)
        output.writeframes(b"\x00\x00" * int(16000 * seconds))
    return stream.getvalue()


class SpeechInputTests(unittest.TestCase):
    def test_invalid_audio_is_rejected_before_model_loading(self):
        with patch("speech.faster_whisper.get_model") as model:
            for audio in [b"", b"not-an-audio-file", silent_wav(0.1), silent_wav(32)]:
                with self.assertRaises(SpeechInputError):
                    transcribe(audio)
            model.assert_not_called()

    def test_decoder_and_segment_generator_produce_portuguese_draft(self):
        model = Mock()
        model.transcribe.return_value = (iter([Mock(text=" Procura leite. "), Mock(text=" Mostra duas opções. ")]), None)
        with patch("speech.faster_whisper.get_model", return_value=model):
            self.assertEqual(transcribe(silent_wav(1)), "Procura leite. Mostra duas opções.")
        self.assertEqual(model.transcribe.call_args.kwargs["language"], "pt")
        self.assertTrue(model.transcribe.call_args.kwargs["vad_filter"])

    def test_empty_transcription_is_rejected(self):
        model = Mock()
        model.transcribe.return_value = (iter([]), None)
        with patch("speech.faster_whisper.get_model", return_value=model), self.assertRaises(SpeechInputError):
            transcribe(silent_wav(1))


if __name__ == "__main__":
    unittest.main()
