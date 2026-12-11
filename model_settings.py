"""Multi-provider AI credentials, active provider selection, and subprocess configuration."""
import base64
import ctypes
import json
import os
import uuid
from ctypes import wintypes
from importlib.util import find_spec
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_MODEL = "deepseek-v4-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com"
DATA_DIR = Path(__file__).resolve().parent / "data"
PATH = DATA_DIR / "deepseek-settings.json"
PROVIDERS_PATH = DATA_DIR / "model-providers.json"
ENV_PATH = DATA_DIR.parent / ".env"

ENV_PROVIDER_ID = "env-deepseek"


def file_settings():
    try:
        lines = ENV_PATH.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return {}
    result = {}
    for line in lines:
        if line.lstrip().startswith("#"):
            continue
        name, separator, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if separator and name in {"DEEPSEEK_API_KEY", "DSH_MODEL", "DEEPSEEK_BASE_URL"}:
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                value = value[1:-1]
            result[name] = value
    return result


class DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_byte))]


def protect(data, decrypt=False):
    if os.name != "nt":
        return data
    buffer = ctypes.create_string_buffer(data)
    source = DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    result = DataBlob()
    api = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not api(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError("Cannot access the Windows user credential store")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(result.data, ctypes.c_void_p))


def _encode_key(key: str) -> str:
    if not key:
        return ""
    return base64.b64encode(protect(key.encode("utf-8"), decrypt=False)).decode("ascii")


def _decode_key(encoded: str) -> str:
    if not encoded:
        return ""
    try:
        return protect(base64.b64decode(encoded, validate=True), decrypt=True).decode("utf-8")
    except (OSError, ValueError, TypeError):
        return ""


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return key[:2] + "••••"
    return f"{key[:4]}••••{key[-4:]}"


def _env_default_provider():
    settings = file_settings()
    model = os.getenv("DSH_MODEL") or settings.get("DSH_MODEL") or DEFAULT_MODEL
    base_url = (os.getenv("DEEPSEEK_BASE_URL") or settings.get("DEEPSEEK_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    if key := os.getenv("DEEPSEEK_API_KEY"):
        source = "environment"
    elif key := settings.get("DEEPSEEK_API_KEY"):
        source = "dotenv"
    else:
        try:
            saved = json.loads(PATH.read_text(encoding="utf-8"))
            key = _decode_key(saved["key"])
            model = saved.get("model") or model
            source = "local"
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            key = ""
            source = "unset"
    return {
        "id": ENV_PROVIDER_ID,
        "name": "DeepSeek（默认 .env）",
        "preset": "deepseek",
        "base_url": base_url,
        "model": model,
        "api_key": key,
        "source": source,
        "builtin": True,
    }


def _load_store():
    try:
        raw = json.loads(PROVIDERS_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {
                "active_id": str(raw.get("active_id") or ENV_PROVIDER_ID),
                "providers": list(raw.get("providers") or []),
            }
    except (FileNotFoundError, OSError, ValueError, TypeError):
        pass
    return {"active_id": ENV_PROVIDER_ID, "providers": []}


def _save_store(store):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROVIDERS_PATH.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")


def _all_providers_internal():
    store = _load_store()
    items = [_env_default_provider()]
    for entry in store["providers"]:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        key = _decode_key(entry.get("key_enc", ""))
        items.append({
            "id": str(entry["id"]),
            "name": str(entry.get("name") or entry.get("model") or "自定义模型"),
            "preset": str(entry.get("preset") or "custom"),
            "base_url": str(entry.get("base_url") or DEFAULT_BASE_URL).rstrip("/"),
            "model": str(entry.get("model") or DEFAULT_MODEL),
            "api_key": key,
            "source": "custom",
            "builtin": False,
        })
    active_id = store.get("active_id") or ENV_PROVIDER_ID
    if not any(p["id"] == active_id for p in items):
        active_id = ENV_PROVIDER_ID
    return items, active_id


def list_providers_public():
    items, active_id = _all_providers_internal()
    public = []
    for p in items:
        public.append({
            "id": p["id"],
            "name": p["name"],
            "preset": p["preset"],
            "base_url": p["base_url"],
            "model": p["model"],
            "configured": bool(p["api_key"]) or p["preset"] == "ollama",
            "key_preview": mask_key(p["api_key"]),
            "source": p["source"],
            "builtin": p["builtin"],
            "active": p["id"] == active_id,
        })
    return public, active_id


def active_provider():
    items, active_id = _all_providers_internal()
    for p in items:
        if p["id"] == active_id:
            return p
    return items[0]


def get_provider(provider_id: str):
    items, _ = _all_providers_internal()
    for p in items:
        if p["id"] == provider_id:
            return p
    return None


def upsert_provider(*, provider_id: str = "", name: str, preset: str, base_url: str, model: str, api_key: str = "", activate: bool = True):
    name = name.strip()[:80]
    base_url = base_url.strip().rstrip("/")
    model = model.strip()[:120]
    preset = (preset or "custom").strip()[:40]
    if not name:
        raise ValueError("请填写配置名称。")
    if not base_url.startswith(("http://", "https://")):
        raise ValueError("API Base URL 必须以 http:// 或 https:// 开头。")
    if not model:
        raise ValueError("请填写模型名称（Model ID）。")
    if api_key and any(c.isspace() or not c.isascii() for c in api_key):
        raise ValueError("API Key 包含非法空白或非 ASCII 字符，请重新检查。")
    if provider_id == ENV_PROVIDER_ID:
        raise ValueError("默认 .env 配置为只读项，请新增自定义配置来覆盖。")

    store = _load_store()
    providers = store["providers"]
    existing = next((p for p in providers if p.get("id") == provider_id), None) if provider_id else None

    if existing:
        existing["name"] = name
        existing["preset"] = preset
        existing["base_url"] = base_url
        existing["model"] = model
        if api_key.strip():
            existing["key_enc"] = _encode_key(api_key.strip())
        target_id = existing["id"]
    else:
        if not api_key.strip() and preset != "ollama":
            raise ValueError("请填写 API Key（本地 Ollama 可留空）。")
        target_id = "ai-" + uuid.uuid4().hex[:8]
        providers.append({
            "id": target_id,
            "name": name,
            "preset": preset,
            "base_url": base_url,
            "model": model,
            "key_enc": _encode_key(api_key.strip() or ("ollama" if preset == "ollama" else "")),
        })

    if activate:
        store["active_id"] = target_id
    _save_store(store)
    return target_id


def select_provider(provider_id: str):
    items, _ = _all_providers_internal()
    if not any(p["id"] == provider_id for p in items):
        raise ValueError("未找到指定的模型配置。")
    store = _load_store()
    store["active_id"] = provider_id
    _save_store(store)
    return active_provider()


def delete_provider(provider_id: str):
    if provider_id == ENV_PROVIDER_ID:
        raise ValueError("内置默认配置不可删除。")
    store = _load_store()
    before = len(store["providers"])
    store["providers"] = [p for p in store["providers"] if p.get("id") != provider_id]
    if len(store["providers"]) == before:
        raise ValueError("未找到要删除的模型配置。")
    if store.get("active_id") == provider_id:
        store["active_id"] = ENV_PROVIDER_ID
    _save_store(store)


def configuration():
    p = active_provider()
    return p["api_key"], p["model"], p["source"]


def sdk_available():
    return find_spec("deepseek_harness") is not None


def runtime_environment():
    p = active_provider()
    env = dict(os.environ, DEEPSEEK_API_KEY=p["api_key"], DSH_MODEL=p["model"])
    if p["base_url"] and p["base_url"] != DEFAULT_BASE_URL:
        env["DEEPSEEK_BASE_URL"] = p["base_url"]
    return env


def check_key(key, base_url: str = "", model: str = "", name: str = "模型服务"):
    target_url = (base_url or active_provider()["base_url"] or DEFAULT_BASE_URL).rstrip("/")
    if key and any(char.isspace() or not char.isascii() for char in key):
        return False, "请检查 API Key 格式，不应包含空格或中文字符。"
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    models_url = target_url + "/models"
    request = Request(models_url, headers=headers)
    try:
        with urlopen(request, timeout=12) as result:
            return result.status == 200, f"{name} 连通性测试通过（{model or '已验证'}）。"
    except HTTPError as exc:
        if exc.code in {401, 403}:
            return False, f"{name} 拒绝了此 API Key（HTTP {exc.code}），请核对密钥状态。"
        if exc.code == 404:
            # Some OpenAI-compatible relays only expose /chat/completions
            ping_body = json.dumps({
                "model": model or DEFAULT_MODEL,
                "max_tokens": 1,
                "messages": [{"role": "user", "content": "hi"}],
            }).encode("utf-8")
            ping_req = Request(
                target_url + "/chat/completions",
                data=ping_body,
                headers={**headers, "Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urlopen(ping_req, timeout=15) as res2:
                    return res2.status == 200, f"{name} 对话接口连通性测试通过（{model}）。"
            except HTTPError as exc2:
                return False, f"{name} 测试失败（HTTP {exc2.code}），请检查 Base URL、模型名或额度。"
            except (TimeoutError, URLError):
                return False, f"无法连接 {name}（{target_url}），请检查网络或地址。"
        return False, f"{name} 暂未通过验证（HTTP {exc.code}）。"
    except (TimeoutError, URLError):
        return False, f"无法连接 {name}（{target_url}），请检查网络或地址。"
