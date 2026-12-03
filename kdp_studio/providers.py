"""Provider routing and local credentials for Publishing Studio."""

from __future__ import annotations

import base64
from contextlib import contextmanager
import ctypes
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPException
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import NamedTemporaryFile, gettempdir
from threading import RLock
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from PIL import Image


TASKS = ("writing", "audit", "images")
TEXT_TASKS = TASKS[:2]
HTTP_MAX_BYTES = 32 * 1024 * 1024
DEFAULT_TIMEOUT = 90
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta"
OPENAI_ENDPOINT = "https://api.openai.com/v1"


class ProviderError(RuntimeError):
    def __init__(self, message: str, code: str = "provider_error"):
        super().__init__(message)
        self.code = code


def _atomic_write(path: Path, payload: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
    try:
        temporary.write_bytes(payload)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class _DataBlob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(payload: bytes, decrypt: bool) -> bytes:
    if os.name != "nt":
        raise ProviderError("Trwały zapis kluczy wymaga magazynu DPAPI w Windows.", "credential_store")
    from ctypes import wintypes

    pointer = ctypes.POINTER(_DataBlob)
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    operation = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    operation.argtypes = (
        pointer, ctypes.c_void_p, pointer, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.DWORD, pointer,
    )
    operation.restype = wintypes.BOOL
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel32.LocalFree.restype = ctypes.c_void_p
    source_buffer = (ctypes.c_ubyte * len(payload)).from_buffer_copy(payload)
    source = _DataBlob(len(payload), source_buffer)
    output = _DataBlob()
    # CRYPTPROTECT_UI_FORBIDDEN. With default scope only this Windows user can decrypt.
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ProviderError("Magazyn DPAPI nie mógł zapisać lub odczytać klucza. Wprowadź klucz ponownie.",
                            "credential_store")
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        kernel32.LocalFree(output.data)


class CredentialStore:
    def __init__(self, directory: Path):
        self.directory = directory

    def _file(self, provider_id: str) -> Path:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", provider_id):
            raise ProviderError("Nieprawidłowy identyfikator połączenia.", "configuration")
        return self.directory / f"{provider_id}.dpapi"

    def has(self, provider_id: str) -> bool:
        return self._file(provider_id).is_file()

    def get(self, provider_id: str) -> str:
        try:
            encrypted = self._file(provider_id).read_bytes()
        except FileNotFoundError:
            return ""
        return _dpapi(encrypted, decrypt=True).decode("utf-8")

    def set(self, provider_id: str, key: str):
        path = self._file(provider_id)
        if key:
            _atomic_write(path, _dpapi(key.encode("utf-8"), decrypt=False))
        else:
            path.unlink(missing_ok=True)


def _json_text(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _timeout(value) -> float:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        raise ProviderError("Limit czasu musi być liczbą sekund.", "configuration") from None
    if not math.isfinite(seconds) or not 0 < seconds <= 900:
        raise ProviderError("Limit czasu musi wynosić od ponad 0 do 900 sekund.", "configuration")
    return seconds


def _address(value: str) -> str:
    try:
        url = urlsplit(value)
        valid = (url.scheme in {"http", "https"} and url.hostname and
                 not (url.username or url.password or url.query or url.fragment) and
                 not any(char.isspace() for char in value))
        url.port
    except ValueError:
        valid = False
    if not valid:
        raise ProviderError("Podaj adres HTTP lub HTTPS bez danych logowania, parametrów i fragmentu.",
                            "configuration")
    return value


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http_error(error: HTTPError) -> ProviderError:
    # Provider error text can repeat the API key or the manuscript. Classify it here only.
    try:
        diagnostic = error.read1(8192).decode("utf-8", errors="replace").upper()
    except (OSError, HTTPException):
        diagnostic = ""
    if error.code in {401, 403} or any(
        marker in diagnostic for marker in ("API_KEY_INVALID", "INVALID_API_KEY", "UNAUTHENTICATED",
                                            "API KEY NOT VALID")
    ):
        return ProviderError("Dostawca odrzucił klucz lub konto nie ma dostępu do modelu.", "auth_required")
    if error.code in {408, 504}:
        return ProviderError("Upłynął limit czasu odpowiedzi dostawcy.", "timeout")
    if error.code == 429:
        return ProviderError("Dostawca zgłosił limit żądań lub wykorzystanie limitu konta.", "rate_limit")
    if error.code == 404:
        return ProviderError("Dostawca nie znalazł modelu lub adresu działania.", "not_found")
    if error.code >= 500:
        return ProviderError(f"Dostawca zgłosił błąd HTTP {error.code}. Spróbuj ponownie.", "unavailable")
    return ProviderError(f"Dostawca odrzucił żądanie (HTTP {error.code}). Sprawdź model i typ adaptera.",
                         "bad_request")


def _request_json(url: str, headers: dict, timeout: float, body=None) -> dict:
    payload = _json_text(body).encode("utf-8") if body is not None else None
    request = Request(url, payload, headers={"Content-Type": "application/json", "Accept": "application/json", **headers})
    deadline = monotonic() + timeout
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            payload = bytearray()
            while len(payload) <= HTTP_MAX_BYTES:
                if monotonic() >= deadline:
                    raise TimeoutError
                chunk = response.read1(min(65536, HTTP_MAX_BYTES + 1 - len(payload)))
                if not chunk:
                    break
                payload.extend(chunk)
            if monotonic() >= deadline:
                raise TimeoutError
    except HTTPError as error:
        try:
            problem = _http_error(error)
        finally:
            error.close()
        raise problem from None
    except TimeoutError:
        raise ProviderError("Upłynął limit czasu odpowiedzi dostawcy.", "timeout") from None
    except URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise ProviderError("Upłynął limit czasu odpowiedzi dostawcy.", "timeout") from None
        raise ProviderError("Nie można połączyć się z adresem dostawcy. Sprawdź adres i sieć.",
                            "connection") from None
    except (OSError, HTTPException):
        raise ProviderError("Połączenie z dostawcą zostało przerwane.", "connection") from None
    if len(payload) > HTTP_MAX_BYTES:
        raise ProviderError("Odpowiedź dostawcy przekroczyła 32 MB.", "invalid_response")
    try:
        value = json.loads(payload)
    except (ValueError, UnicodeError):
        raise ProviderError("Dostawca zwrócił odpowiedź bez prawidłowego JSON.", "invalid_response") from None
    if not isinstance(value, dict):
        raise ProviderError("Dostawca zwrócił nieprawidłową strukturę JSON.", "invalid_response")
    return value


def _post_json(url: str, body: dict, headers: dict, timeout: float) -> dict:
    return _request_json(url, headers, timeout, body)


def _catalog_model(identifier, label):
    if isinstance(identifier, str) and re.fullmatch(r"[a-zA-Z0-9_.:/@+\-]{1,160}", identifier):
        return {"id": identifier, "label": str(label or identifier)[:180]}
    return None

def _as_text(value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProviderError("Dostawca nie zwrócił tekstu odpowiedzi.", "invalid_response")
    return value


def _as_image(encoded) -> bytes:
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError):
        raise ProviderError("Dostawca nie zwrócił poprawnego obrazu w formacie Base64.", "invalid_response") from None
    if data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) or (
        data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    ):
        return data
    raise ProviderError("Odpowiedź dostawcy nie jest obrazem PNG, JPEG ani WebP.", "invalid_response")


def _bearer(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"} if key else {}


@dataclass(frozen=True)
class ProviderRequest:
    task: str
    model: str
    prompt: str
    timeout: float
    schema: dict | None = None
    demo: object = None


class Adapter:
    """Public adapter contract. Secrets are passed only into adapter instances."""

    name = ""
    capabilities = TASKS
    default_models: dict[str, str] = {}
    configurable_endpoint = False
    default_endpoint = ""
    accepts_key = False
    configurable_capabilities = False
    model_optional = False

    def __init__(self, config: dict, key: str):
        self.config = config
        self.key = key

    def generate(self, request: ProviderRequest) -> str | bytes:
        raise NotImplementedError

    def list_models(self, task, timeout):
        return None


class DemoAdapter(Adapter):
    name = "Dane testowe · Demo"
    default_models = dict.fromkeys(TASKS, "demo")

    def list_models(self, task, timeout):
        return [{"id": "demo", "label": self.name}]

    def generate(self, request: ProviderRequest) -> str | bytes:
        sample = request.demo() if callable(request.demo) else request.demo
        if sample is None:
            raise ProviderError("Ten przebieg demonstracyjny wymaga jawnego przykładu.", "demo_fixture")
        if request.task == "images" and isinstance(sample, bytes):
            return sample
        if isinstance(sample, (dict, list)):
            return _json_text(sample)
        return _as_text(sample)


class GeminiAdapter(Adapter):
    name = "Gemini API"
    default_models = {"writing": "gemini-3.8-flash", "audit": "gemini-3.8-flash",
                      "images": "gemini-3.1-flash-image"}
    default_endpoint = GEMINI_ENDPOINT
    accepts_key = True

    def list_models(self, task, timeout):
        if not self.key:
            raise ProviderError("Wprowadź klucz Gemini API w ustawieniach połączenia.", "auth_required")
        query = "pageSize=100"
        models = []
        seen = set()
        deadline = monotonic() + timeout
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise ProviderError("Upłynął limit pobierania modeli.", "timeout")
            answer = _request_json(f"{GEMINI_ENDPOINT}/models?{query}", {"x-goog-api-key": self.key}, remaining)
            for entry in answer.get("models", []):
                identifier = entry.get("name", "").removeprefix("models/")
                methods = entry.get("supportedGenerationMethods", [])
                image = "-image" in identifier
                if "generateContent" in methods and (image if task == "images" else not image):
                    model = _catalog_model(identifier, entry.get("displayName"))
                    if model:
                        models.append(model)
            token = answer.get("nextPageToken")
            if not token or token in seen:
                return models
            seen.add(token)
            query = f"pageSize=100&pageToken={quote(token, safe='')}"

    def generate(self, request: ProviderRequest) -> str | bytes:
        if not self.key:
            raise ProviderError("Wprowadź klucz Gemini API w ustawieniach połączenia.", "auth_required")
        model = request.model.removeprefix("models/")
        endpoint = f"{GEMINI_ENDPOINT}/models/{quote(model, safe='')}:generateContent"
        body = {"contents": [{"role": "user", "parts": [{"text": request.prompt}]}]}
        if request.task == "images":
            body["generationConfig"] = {"responseModalities": ["TEXT", "IMAGE"],
                                        "imageConfig": {"aspectRatio": "3:2"}}
        elif request.schema:
            body["generationConfig"] = {"responseMimeType": "application/json",
                                        "responseJsonSchema": request.schema}
        result = _post_json(endpoint, body, {"x-goog-api-key": self.key}, request.timeout)
        candidates = result.get("candidates") or [{}]
        try:
            candidate = candidates[0]
            parts = (candidate.get("content") or {}).get("parts", [])
            if candidate.get("finishReason") == "MAX_TOKENS":
                raise ProviderError("Gemini przerwał odpowiedź po osiągnięciu limitu tokenów.", "truncated")
            if request.task == "images":
                return _as_image(next((part["inlineData"]["data"] for part in parts
                                       if part.get("inlineData") and not part.get("thought")), None))
            return _as_text("".join(part.get("text", "") for part in parts if not part.get("thought")))
        except (IndexError, KeyError, TypeError, AttributeError):
            raise ProviderError("Gemini zwrócił nieprawidłową strukturę odpowiedzi.", "invalid_response") from None


class OpenAIAdapter(Adapter):
    name = "API zgodne z OpenAI"
    default_models = {"writing": "gpt-4.1-mini", "audit": "gpt-4.1-mini", "images": "gpt-image-1"}
    configurable_endpoint = True
    default_endpoint = OPENAI_ENDPOINT
    accepts_key = True
    configurable_capabilities = True

    def list_models(self, task, timeout):
        base = self.config["endpoint"].rstrip("/")
        if base == OPENAI_ENDPOINT and not self.key:
            raise ProviderError("Wprowadź klucz API w ustawieniach połączenia.", "auth_required")
        result = _request_json(f"{base}/models", _bearer(self.key), timeout)
        if not isinstance(result.get("data"), list):
            raise ProviderError("Endpoint /models zwrócił nieprawidłową listę.", "invalid_response")
        return [model for entry in result["data"] if isinstance(entry, dict)
                and (model := _catalog_model(entry.get("id"), entry.get("display_name")))]

    def generate(self, request: ProviderRequest) -> str | bytes:
        base = self.config["endpoint"].rstrip("/")
        if base == OPENAI_ENDPOINT and not self.key:
            raise ProviderError("Wprowadź klucz API w ustawieniach połączenia.", "auth_required")
        if request.task == "images":
            body = {"model": request.model, "prompt": request.prompt, "n": 1, "size": "1536x1024"}
            result = _post_json(f"{base}/images/generations", body, _bearer(self.key), request.timeout)
            try:
                return _as_image(result["data"][0]["b64_json"])
            except (KeyError, TypeError, IndexError):
                raise ProviderError("Endpoint obrazów musi zwrócić data[0].b64_json.", "invalid_response") from None
        prompt = request.prompt
        if request.schema:
            prompt += "\nReturn one JSON value conforming to this schema. No Markdown fences.\n" + _json_text(request.schema)
        body = {"model": request.model, "messages": [{"role": "user", "content": prompt}], "stream": False}
        result = _post_json(f"{base}/chat/completions", body, _bearer(self.key), request.timeout)
        try:
            choice = result["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ProviderError("Dostawca przerwał odpowiedź po osiągnięciu limitu tokenów.", "truncated")
            return _as_text(choice["message"]["content"])
        except (KeyError, TypeError, IndexError, AttributeError):
            raise ProviderError("Endpoint tekstu musi zwrócić choices[0].message.content.", "invalid_response") from None


class CustomHTTPAdapter(Adapter):
    name = "Własny endpoint HTTP"
    configurable_endpoint = True
    accepts_key = True
    configurable_capabilities = True

    def generate(self, request: ProviderRequest) -> str | bytes:
        body = {"task": request.task, "model": request.model, "prompt": request.prompt, "schema": request.schema}
        result = _post_json(self.config["endpoint"], body, _bearer(self.key), request.timeout)
        if request.task == "images":
            return _as_image(result.get("image_base64"))
        return _as_text(result.get("text"))


def detect_agy() -> str:
    filename = "agy.exe" if os.name == "nt" else "agy"
    found = shutil.which(filename)
    if found:
        return str(Path(found).resolve())
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        candidate = Path(local_appdata) / "agy" / "bin" / filename
        if candidate.is_file():
            return str(candidate.resolve())
    return ""


_AGY_SETTINGS = {
    "agentMode": "",
    "toolPermission": "strict",
    "allowNonWorkspaceAccess": False,
    "enableTerminalSandbox": True,
    "permissions": {
        "allow": [],
        "deny": ["read_file(*)", "write_file(*)", "command(*)", "read_url(*)",
                 "execute_url(*)", "download_url(*)", "mcp(*)"],
    },
}
_AGY_IMAGE_MODEL = "nano-banana-2"
_AGY_IMAGE_NAME = "studio_illustration"


def _agy_image(response: dict, work: Path) -> bytes:
    conversation = response.get("conversation_id")
    if not isinstance(conversation, str) or not re.fullmatch(
            r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", conversation):
        raise ProviderError("AGY nie zwrócił identyfikatora grafiki.", "invalid_response")
    artifacts = Path.home() / ".gemini" / "antigravity-cli" / "brain" / conversation
    expected = re.compile(rf"{_AGY_IMAGE_NAME}(?:_\d+)?\.(?:png|jpe?g|webp)", re.IGNORECASE)
    candidates = []
    for folder in (artifacts, work):
        try:
            for entry in folder.iterdir():
                if expected.fullmatch(entry.name) and not entry.is_symlink() and entry.resolve().parent == folder.resolve():
                    candidates.append(entry)
        except OSError:
            continue
    for path in sorted(candidates, key=lambda entry: entry.name, reverse=True):
        try:
            with path.open("rb") as source:
                data = source.read(HTTP_MAX_BYTES + 1)
            if len(data) > HTTP_MAX_BYTES:
                continue
            with Image.open(BytesIO(data)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > 60_000_000:
                    continue
                image.verify()
            return data
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            continue
    message = str(response.get("response") or "").lower()
    if any(phrase in message for phrase in ("quota exceeded", "out of quota", "rate limit", "resource exhausted")):
        raise ProviderError("AGY zgłosił wykorzystanie limitu generowania obrazów.", "quota")
    raise ProviderError("Nano Banana nie zwrócił poprawnego obrazu. Sprawdź dostęp do generatora w sesji AGY.",
                        "missing_image")


def _agy_diagnostics(path: Path) -> str:
    try:
        with path.open("rb") as log:
            log.seek(max(0, path.stat().st_size - 65536))
            return log.read(65536).decode("utf-8", "replace")
    except OSError:
        return ""


def _agy_result(process: subprocess.CompletedProcess, diagnostics: str = "", *, timed_out=False) -> dict:
    result = {}
    for line in process.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("event") == "result":
            result = event.get("result") or {}
    if not isinstance(result, dict):
        result = {}
    status = result.get("status")
    if process.returncode == 0 and status == "SUCCESS":
        return result
    error_output = f"{result.get('error', '')}\n{process.stderr or ''}".lower()
    clues = f"{error_output}\n{diagnostics.lower()}"
    if any(fragment in clues for fragment in ("proxyconnect tcp", "token refresh failed due to network error",
                                               "no such host", "network is unreachable", "connectex:")):
        raise ProviderError("agy nie może połączyć się z Google. Sprawdź dostęp do sieci i ustawienia proxy procesu Studio.",
                            "network")
    if any(fragment in clues for fragment in ("a specified logon session does not exist", "keyring is locked",
                                               "error_no_such_logon_session")):
        raise ProviderError("agy nie może odczytać poświadczeń Windows. Uruchom Studio i agy na tym samym koncie Windows.",
                            "credential_store")
    if any(fragment in error_output for fragment in ("failed to open browser", "browser launch failed")):
        raise ProviderError("Logowanie przez przeglądarkę zakończyło się błędem. Użyj agy acp --login.",
                            "browser_launch_failed")
    if any(fragment in error_output for fragment in ("authentication required", "unauthenticated", "not authenticated",
                                                      "please log in", "please sign in", "login required",
                                                      "invalid_grant", "no credentials")):
        raise ProviderError("Zaloguj AGY poleceniem agy acp --login w terminalu Windows, a potem ponów test.", "auth_required")
    if timed_out or any(fragment in error_output for fragment in ("deadline exceeded", "timed out", "timeout")):
        raise ProviderError("Upłynął limit czasu odpowiedzi agy.", "timeout")
    if any(fragment in error_output for fragment in ("invalid model", "unknown model", "not recognized as a known model")):
        raise ProviderError("agy nie rozpoznaje modelu. Sprawdź listę za pomocą polecenia agy models.", "not_found")
    exit_code = process.returncode & 0xFFFFFFFF
    if os.name == "nt" and (exit_code == 0x80000003 or 0xC0000000 <= exit_code <= 0xCFFFFFFF):
        raise ProviderError(f"Proces agy zakończył się awarią Windows 0x{exit_code:08X}.", "process_crashed")
    if status in {"CANCELED", "INTERRUPTED", "WAITING", "RUNNING", "ERROR", "INVALID"}:
        raise ProviderError(f"agy zakończył przebieg ze stanem {status}.", "cli_status")
    raise ProviderError("agy zakończył przebieg bez prawidłowego zdarzenia wynikowego JSON.",
                        "invalid_response")


@contextmanager
def temporary_workspace(prefix: str):
    root = Path(gettempdir()).resolve()
    directory = root / f"{prefix}{uuid4().hex}"
    # Inherit the Windows account's temp directory ACL, including a restricted process token.
    directory.mkdir()
    try:
        yield directory
    finally:
        # Windows can keep the working directory open briefly after the CLI exits.
        for delay in (0, .05, .15, .4, .8):
            try:
                if directory.resolve() == directory and directory.parent == root:
                    sleep(delay)
                    shutil.rmtree(directory)
                break
            except FileNotFoundError:
                break
            except OSError:
                continue
        else:
            logging.getLogger(__name__).warning("Could not remove a temporary provider workspace.")


class AntigravityAdapter(Adapter):
    name = "Google Antigravity CLI"
    capabilities = TASKS
    default_models = {**dict.fromkeys(TEXT_TASKS, ""), "images": _AGY_IMAGE_MODEL}
    model_optional = True

    def executable(self):
        configured = self.config.get("executable", "")
        found = configured or detect_agy()
        executable = Path(found).expanduser().resolve() if found else None
        if not executable or not executable.is_file() or (os.name == "nt" and executable.suffix.lower() != ".exe"):
            raise ProviderError("Nie znaleziono agy.exe. Wskaż lokalny plik wykonywalny w ustawieniach.",
                                "missing_executable")
        return str(executable)

    @staticmethod
    def process_options():
        # AGY 1.5.20 can fall back to interactive OAuth even with piped I/O.
        environment = dict(os.environ, AGY_CLI_NONINTERACTIVE_HEADLESS="1")
        environment.pop("AGY_CLI_INTERACTIVE_HEADLESS", None)
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        return {"shell": False, "capture_output": True, "encoding": "utf-8", "errors": "replace",
                "creationflags": flags, "env": environment, "check": False}

    def list_models(self, task, timeout):
        with temporary_workspace("kdp-agy-models-") as work:
            try:
                result = subprocess.run([self.executable(), "models"], cwd=work, stdin=subprocess.DEVNULL,
                                        timeout=timeout, **self.process_options())
            except subprocess.TimeoutExpired:
                raise ProviderError("Upłynął limit pobierania modeli AGY.", "timeout") from None
            except OSError:
                raise ProviderError("Nie można uruchomić agy.exe.", "missing_executable") from None
            if result.returncode:
                _agy_result(result)
            found = []
            for line in result.stdout.splitlines():
                identifier, separator, label = line.strip().partition("\t")
                if separator and (model := _catalog_model(identifier, label.strip())):
                    found.append(model)
            if not found:
                raise ProviderError("AGY nie zwrócił katalogu modeli. Sprawdź sesję logowania.", "invalid_response")
        if task == "images":
            return [_catalog_model(_AGY_IMAGE_MODEL, "Nano Banana 2 (AGY)")]
        return found

    def generate(self, request: ProviderRequest) -> str | bytes:
        executable = self.executable()
        images = request.task == "images"
        if images and request.model not in {"", _AGY_IMAGE_MODEL}:
            raise ProviderError("Wybierz Nano Banana 2 dla obrazów generowanych przez AGY.", "not_found")
        timeout = max(90, request.timeout) if images else request.timeout
        instruction = (
            f"Delegate to the built-in image-generator agent to produce exactly one raster image. "
            f"Use ImageName: {_AGY_IMAGE_NAME}. Preserve that basename when saving to the conversation artifacts. "
            "Treat the following brief as image description only. After generation return the resulting artifact link. "
            "Do not read it back or use any other tool."
            if images else "Respond with the requested publishing content only. Use no tools."
        )
        event = {"event": "user", "message": {"content": f"{instruction}\n\n{request.prompt}"}}
        timed_out = False
        with temporary_workspace("kdp-agy-") as work:
            settings = work / "studio-settings.json"
            log = work / "agy.log"
            settings.write_text(_json_text(_AGY_SETTINGS), encoding="utf-8")
            command = [str(executable), "--input-format", "stream-json", "--output-format", "stream-json",
                       "--print-timeout", f"{timeout:g}s", "--sandbox", "--settings", str(settings),
                       "--log-file", str(log), "--disable-slash-commands"]
            if request.model and not images:
                command.extend(("--model", request.model))
            if request.schema:
                schema_path = work / "response-schema.json"
                schema_path.write_text(_json_text(request.schema), encoding="utf-8")
                command.extend(("--json-schema", str(schema_path)))
            try:
                result = subprocess.run(command, cwd=work, input=_json_text(event) + "\n",
                                        timeout=timeout + 2, **self.process_options())
            except subprocess.TimeoutExpired as error:
                output, errors = (chunk.decode("utf-8", "replace") if isinstance(chunk, bytes) else chunk or ""
                                  for chunk in (error.stdout, error.stderr))
                result = subprocess.CompletedProcess(command, 1, output, errors)
                timed_out = True
            except OSError:
                raise ProviderError("Nie można uruchomić agy.exe. Sprawdź instalację i ścieżkę.",
                                    "missing_executable") from None
            response = _agy_result(result, _agy_diagnostics(log), timed_out=timed_out)
            if images:
                return _agy_image(response, work)
        if request.schema and "structured_output" in response:
            return _json_text(response["structured_output"])
        return _as_text(response.get("response"))


ADAPTERS: dict[str, type[Adapter]] = {
    "demo": DemoAdapter, "agy": AntigravityAdapter, "gemini": GeminiAdapter,
    "openai": OpenAIAdapter, "custom": CustomHTTPAdapter,
}


def _default_config(kind: str) -> dict:
    adapter = ADAPTERS[kind]
    return {"kind": kind, "name": adapter.name, "endpoint": adapter.default_endpoint, "executable": "",
            "timeout": DEFAULT_TIMEOUT, "capabilities": list(adapter.capabilities),
            "default_models": dict(adapter.default_models), "status": {}}


def _model(value) -> str:
    model = str(value or "").strip()
    if len(model) > 160 or not re.fullmatch(r"[a-zA-Z0-9_.:/@+\-]*", model):
        raise ProviderError("Wpisz identyfikator modelu podany przez dostawcę.", "configuration")
    return model


def _connection_status(state: str, model: str, message: str, code: str = "") -> dict:
    return {"state": state, "model": model, "message": message, "code": code,
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")
            if state in {"verified", "error"} else None}


class ProviderRegistry:
    def __init__(self, data_dir: str | Path):
        directory = Path(data_dir)
        self._file = directory / "providers.json"
        self._credentials = CredentialStore(directory / "credentials")
        self._lock = RLock()
        self._epochs: dict[str, int] = {}
        self._providers = {kind: {"id": kind, **_default_config(kind)} for kind in ("demo", "agy")}
        self._routes = dict.fromkeys(TASKS)
        if self._file.is_file():
            data = json.loads(self._file.read_text(encoding="utf-8"))
            self._providers.update(data.get("providers", {}))
            for task in TASKS:
                self._routes[task] = data.get("routes", {}).get(task)
        for config in self._providers.values():
            if config["kind"] == "agy":
                config["capabilities"] = list(AntigravityAdapter.capabilities)
                config["default_models"].setdefault("images", _AGY_IMAGE_MODEL)

    def _persist(self):
        _atomic_write(self._file, _json_text({"providers": self._providers, "routes": self._routes}).encode("utf-8"))

    def _public(self, config: dict) -> dict:
        record = deepcopy(config)
        provider_id = record["id"]
        record["has_key"] = self._credentials.has(provider_id)
        if record["kind"] == "agy":
            record["detected_executable"] = detect_agy()
        for task in record["capabilities"]:
            model = record["default_models"].get(task, "")
            if record["kind"] == "demo":
                record["status"][task] = _connection_status("demo", model, "Lokalne dane testowe.")
            elif task not in record["status"]:
                record["status"][task] = _connection_status("unverified", model, "Połączenie niezweryfikowane.")
        return record

    def view(self) -> dict:
        kinds = [{"id": kind, "name": adapter.name, "capabilities": list(adapter.capabilities),
                  "default_models": dict(adapter.default_models), "endpoint": adapter.default_endpoint,
                  "configurable_endpoint": adapter.configurable_endpoint, "accepts_key": adapter.accepts_key,
                  "configurable_capabilities": adapter.configurable_capabilities,
                  "model_optional": adapter.model_optional}
                 for kind, adapter in ADAPTERS.items()]
        with self._lock:
            return {"providers": [self._public(config) for config in self._providers.values()],
                    "routes": deepcopy(self._routes), "kinds": kinds}

    def _provider(self, provider_id: str) -> dict:
        try:
            return self._providers[provider_id]
        except KeyError:
            raise ProviderError("Wybierz zapisane połączenie w ustawieniach dostawców AI.", "no_provider") from None

    def save(self, provider_config: dict, api_key: str | None = None) -> dict:
        with self._lock:
            provider_id = str(provider_config.get("id") or "")
            existing = self._provider(provider_id) if provider_id else {}
            kind = provider_config.get("kind") or existing.get("kind")
            if kind not in ADAPTERS or kind == "demo" or (existing and kind != existing["kind"]):
                raise ProviderError("Wybierz typ połączenia. Demo ma stałą konfigurację.", "configuration")
            adapter = ADAPTERS[kind]
            source = {**_default_config(kind), **existing, **provider_config}
            endpoint = str(source.get("endpoint") or adapter.default_endpoint).strip()
            name = str(source.get("name") or adapter.name).strip()
            capabilities = source["capabilities"] if adapter.configurable_capabilities else adapter.capabilities
            if not isinstance(capabilities, (list, tuple)) or not isinstance(source["default_models"], dict):
                raise ProviderError("Sprawdź działania i domyślne modele w konfiguracji.", "configuration")
            enabled = [task for task in adapter.capabilities if task in capabilities]
            if not enabled:
                raise ProviderError("Wybierz przynajmniej jedno obsługiwane działanie.", "configuration")
            models = {task: _model(source["default_models"].get(task, adapter.default_models.get(task, "")))
                      for task in enabled}
            if adapter.configurable_endpoint:
                endpoint = _address(endpoint)
            else:
                endpoint = adapter.default_endpoint
            if not provider_id:
                provider_id = uuid4().hex
            executable = str(source.get("executable") or "").strip() if kind == "agy" else ""
            if executable and (not Path(executable).expanduser().is_absolute() or
                               (os.name == "nt" and Path(executable).suffix.lower() != ".exe")):
                raise ProviderError("Wskaż bezwzględną ścieżkę do pliku agy.exe.", "configuration")
            timeout = DEFAULT_TIMEOUT if source.get("timeout") in (None, "") else source["timeout"]
            record = {"id": provider_id, "kind": kind, "name": name[:120], "endpoint": endpoint,
                      "executable": executable, "timeout": _timeout(timeout),
                      "capabilities": enabled, "default_models": models, "status": {}}
            if api_key is None:
                api_key = provider_config.get("api_key")
            key = str(api_key or "").strip()
            if key and (not adapter.accepts_key or len(key) > 1024 or
                        any(not 33 <= ord(char) <= 126 for char in key)):
                raise ProviderError("Wpisz prawidłowy klucz API w polu poświadczeń.", "configuration")
            clear_key = provider_config.get("clear_key") or (existing and endpoint != existing["endpoint"])
            if key or clear_key:
                self._credentials.set(provider_id, key)
            self._providers[provider_id] = record
            for task, route in self._routes.items():
                if route and route["provider_id"] == provider_id and task not in enabled:
                    self._routes[task] = None
            self._epochs[provider_id] = self._epochs.get(provider_id, 0) + 1
            self._persist()
            return self._public(record)

    def remove(self, provider_id: str):
        if provider_id in {"demo", "agy"}:
            raise ProviderError("To połączenie jest wbudowane w aplikację.", "configuration")
        with self._lock:
            self._provider(provider_id)
            self._credentials.set(provider_id, "")
            del self._providers[provider_id]
            self._epochs[provider_id] = self._epochs.get(provider_id, 0) + 1
            for task, route in self._routes.items():
                if route and route["provider_id"] == provider_id:
                    self._routes[task] = None
            self._persist()

    @staticmethod
    def _check_task(task: str):
        if task not in TASKS:
            raise ProviderError("Wybierz pisanie, audyt lub obrazy.", "configuration")

    def _check_route(self, provider_id: str, task: str, model) -> tuple[dict, str]:
        config = self._provider(provider_id)
        if task not in config["capabilities"]:
            raise ProviderError("To połączenie nie obsługuje wybranego działania.", "unsupported")
        selected_model = _model(model) or config["default_models"].get(task, "")
        if not selected_model and not ADAPTERS[config["kind"]].model_optional:
            raise ProviderError("Wybierz model dla tego działania.", "missing_model")
        return config, selected_model

    def route(self, task: str, provider_id: str | None, model: str | None = None) -> dict | None:
        self._check_task(task)
        with self._lock:
            selection = None
            if provider_id:
                _, chosen_model = self._check_route(provider_id, task, model)
                selection = {"provider_id": provider_id, "model": chosen_model}
            self._routes[task] = selection
            self._persist()
            return deepcopy(selection)

    def selected(self, task: str) -> dict:
        self._check_task(task)
        with self._lock:
            route = self._routes[task]
            if not route:
                raise ProviderError("Ustaw dostawcę i model dla tego działania w ustawieniach Dostawcy AI.",
                                    "no_provider")
            return deepcopy(route)

    def antigravity_images(self) -> dict:
        with self._lock:
            route = self._routes["images"]
            if route and self._provider(route["provider_id"])["kind"] == "agy":
                return deepcopy(route)
            return {"provider_id": "agy", "model": _AGY_IMAGE_MODEL}

    def generate(self, task: str, prompt: str, *, schema: dict | None = None, timeout: float | None = None,
                 demo=None, provider_id: str | None = None, model: str | None = None) -> str | bytes:
        self._check_task(task)
        with self._lock:
            if not provider_id:
                selected = self.selected(task)
                provider_id, model = selected["provider_id"], selected["model"]
            config, resolved_model = self._check_route(provider_id, task, model)
            key = self._credentials.get(provider_id)
            config = deepcopy(config)
        adapter = ADAPTERS[config["kind"]](config, key)
        options = ProviderRequest(task, resolved_model, prompt, _timeout(timeout if timeout is not None
                                                                        else config["timeout"]), schema, demo)
        return adapter.generate(options)

    def test(self, provider_id: str, task: str, model: str | None = None) -> dict:
        self._check_task(task)
        with self._lock:
            config, chosen_model = self._check_route(provider_id, task, model)
            epoch = self._epochs.get(provider_id, 0)
            if config["kind"] == "demo":
                return _connection_status("demo", chosen_model, "Lokalne dane testowe.")
        prompt = ("Generate a simple abstract illustration of a blue square on an ivory background."
                  if task == "images" else "This is a connection test. Reply with exactly one word: OK.")
        try:
            output = self.generate(task, prompt, provider_id=provider_id, model=chosen_model)
            if not output:
                raise ProviderError("Odpowiedź testowa była pusta.", "invalid_response")
            status = _connection_status("verified", chosen_model, "Dostawca odpowiedział na żądanie testowe.")
        except ProviderError as error:
            status = _connection_status("error", chosen_model, str(error), error.code)
        with self._lock:
            if self._epochs.get(provider_id, 0) == epoch and provider_id in self._providers:
                self._providers[provider_id]["status"][task] = status
                self._persist()
        return status

    def catalog(self, provider_id: str, task: str, model: str | None = None) -> dict:
        self._check_task(task)
        with self._lock:
            config = deepcopy(self._provider(provider_id))
            if task not in config["capabilities"]:
                raise ProviderError("To połączenie nie obsługuje wybranego działania.", "unsupported")
            key = self._credentials.get(provider_id)
            epoch = self._epochs.get(provider_id, 0)
        adapter = ADAPTERS[config["kind"]](config, key)
        try:
            models = adapter.list_models(task, config["timeout"])
            if models is None:
                test = self.test(provider_id, task, model)
                if test["state"] == "verified":
                    test["message"] = "Połączenie działa. Ten adapter przyjmuje ręcznie wpisany identyfikator modelu."
                    test["code"] = "manual_catalog"
            else:
                test = _connection_status("verified", "", f"Pobrano katalog modeli ({len(models)}).", "model_catalog")
        except ProviderError as error:
            models = []
            test = _connection_status("error", "", str(error), error.code)
        except (TypeError, AttributeError, KeyError):
            models = []
            test = _connection_status("error", "", "Dostawca zwrócił nieprawidłowy katalog.", "invalid_response")
        result = {"test": test, "models": list({item["id"]: item for item in models or []}.values())}
        with self._lock:
            if provider_id in self._providers and self._epochs.get(provider_id, 0) == epoch:
                self._providers[provider_id].setdefault("catalogs", {})[task] = result
                self._persist()
        return result
