"""Pure settings and worker launch helpers shared by desktop shells."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping

from batch_delays import DELAY_DEFAULTS, read_delays
from desktop_controller import ProcessLaunch


FORM_KEYS = {
    "image_folder",
    "download_folder",
    "profile_dir",
    "batch_size",
    "start_from",
    "auto_next_enabled",
    "auto_next_delay_minutes",
    *DELAY_DEFAULTS,
    "auto_account_fallback_enabled",
    "layout_consistency_enabled",
    "layout_profile_path",
    "theme",
    "language",
    "service",
}
STRING_FORM_KEYS = FORM_KEYS - {"auto_next_enabled", "auto_account_fallback_enabled", "layout_consistency_enabled"}


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


APP_DATA_DIR_NAME = "Batch-WebAI-translator"
LEGACY_APP_DATA_DIR_NAME = "ChatGPT Batch Translator"


def get_data_dir(app_dir: Path | None = None) -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
        new_dir = base / APP_DATA_DIR_NAME
        legacy_dir = base / LEGACY_APP_DATA_DIR_NAME
        if not new_dir.exists() and legacy_dir.exists():
            return legacy_dir
        return new_dir
    return Path(app_dir or get_app_dir())


def make_default_settings(data_dir: Path) -> dict[str, Any]:
    return {
        "image_folder": str(data_dir / "images"),
        "download_folder": str(data_dir / "images_vn"),
        "profile_dir": str(data_dir / "chatgpt_auto_profile"),
        "gemini_profile_dir": str(data_dir / "gemini_auto_profile"),
        "gemini_accounts": [{"id": "gemini-default", "name": "Gemini 1",
                             "profile_dir": str(data_dir / "gemini_auto_profile")}],
        "active_gemini_account_id": "gemini-default",
        "chatgpt_accounts": [{
            "id": "default",
            "name": "ChatGPT 1",
            "profile_dir": str(data_dir / "chatgpt_auto_profile"),
        }],
        "active_chatgpt_account_id": "default",
        "auto_account_fallback_enabled": True,
        "layout_consistency_enabled": False,
        "layout_profile_path": "",
        "batch_size": "10",
        "start_from": "",
        "auto_next_enabled": True,
        "auto_next_delay_minutes": "10",
        **DELAY_DEFAULTS,
        "theme": "system",
        "language": "vi",
        "service": "chatgpt",
    }


def copy_default_settings(defaults: Mapping[str, Any]) -> dict[str, Any]:
    return {
        **defaults,
        "gemini_accounts": [dict(account) for account in defaults.get("gemini_accounts", [])],
        "chatgpt_accounts": [dict(account) for account in defaults["chatgpt_accounts"]],
    }


def load_settings(path: Path, defaults: Mapping[str, Any]) -> dict[str, Any]:
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(saved, dict):
                raise ValueError("settings root must be an object")
            saved.pop("ui_style", None)
            settings = {**copy_default_settings(defaults), **saved}
            if "chatgpt_accounts" not in saved:
                settings["chatgpt_accounts"] = []
            if "active_chatgpt_account_id" not in saved:
                settings["active_chatgpt_account_id"] = ""
            if "gemini_accounts" not in saved:
                settings["gemini_accounts"] = []
            if "gemini_profile_dir" not in saved:
                settings["gemini_profile_dir"] = ""
            return settings
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
    return copy_default_settings(defaults)


def save_settings(path: Path, settings: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".part", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(dict(settings), stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def write_launch_snapshot(settings: Mapping[str, Any], directory: Path) -> Path:
    path = directory / (uuid.uuid4().hex + ".json")
    save_settings(path, settings)
    return path.resolve()


def write_layout_launch_snapshot(settings: Mapping[str, Any], settings_file: Path) -> Path | None:
    """Freeze one book's layout profile for this launch without modifying its source."""
    if settings.get("layout_consistency_enabled") is not True:
        return None
    from dataclasses import asdict, replace
    from layout_profile import LayoutProfile, load_profile

    profile_path = str(settings.get("layout_profile_path", "")).strip()
    if profile_path:
        profile = replace(load_profile(profile_path), enabled=True)
    else:
        output = str(settings.get("download_folder", "")).strip()
        if not output:
            raise ValueError("Choose an output folder before enabling book layout consistency")
        profile = LayoutProfile(enabled=True, output_dir=Path(output).resolve() / "layout_results")
    if profile.approved_sample is not None and not profile.approved_sample.is_file():
        raise ValueError(f"Approved layout sample not found: {profile.approved_sample}")
    payload = asdict(profile)
    payload["output_dir"] = str(profile.output_dir.resolve())
    payload["approved_sample"] = str(profile.approved_sample.resolve()) if profile.approved_sample else None
    path = settings_file.with_suffix(".layout.json")
    if path.exists():
        raise FileExistsError(f"Layout launch snapshot already exists: {path}")
    save_settings(path, payload)
    return path.resolve()


def _account_list(settings, key):
    accounts: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    raw_accounts = settings.get(key, [])
    if isinstance(raw_accounts, list):
        for raw in raw_accounts:
            if not isinstance(raw, dict):
                continue
            account_id = str(raw.get("id", "")).strip()
            name = str(raw.get("name", "")).strip()
            profile_dir = str(raw.get("profile_dir", "")).strip()
            folded = name.casefold()
            if not account_id or not profile_dir or account_id in seen_ids or folded in seen_names:
                continue
            accounts.append({"id": account_id, "name": name, "profile_dir": profile_dir})
            seen_ids.add(account_id)
            seen_names.add(folded)

    return accounts


def normalize_gemini_accounts(settings, data_dir):
    accounts = _account_list(settings, "gemini_accounts")
    if not accounts:
        profile = settings.get("gemini_profile_dir") or (
            settings.get("profile_dir") if settings.get("service") == "gemini" else None)
        accounts = [{"id": "gemini-default", "name": "Gemini 1",
                     "profile_dir": profile or str(data_dir / "gemini_auto_profile")}]
    if len(accounts) == 1 and accounts[0]["id"] == "gemini-default" and settings.get("gemini_profile_dir"):
        accounts[0]["profile_dir"] = settings["gemini_profile_dir"]
    active = next((a for a in accounts if a["id"] == settings.get("active_gemini_account_id")), accounts[0])
    settings["gemini_accounts"] = accounts
    settings["active_gemini_account_id"] = active["id"]
    settings["gemini_profile_dir"] = active["profile_dir"]
    return accounts


def normalize_chatgpt_accounts(settings: dict[str, Any], data_dir: Path) -> list[dict[str, str]]:
    accounts = _account_list(settings, "chatgpt_accounts")
    service = str(settings.get("service", "chatgpt")).lower()
    legacy_profile = str(settings.get("profile_dir", "")).strip()
    if not accounts:
        profile = legacy_profile if service == "chatgpt" and legacy_profile else str(data_dir / "chatgpt_auto_profile")
        accounts = [{"id": "default", "name": "ChatGPT 1", "profile_dir": profile}]

    account_ids = {account["id"] for account in accounts}
    active_id = str(settings.get("active_chatgpt_account_id", "")).strip()
    if active_id not in account_ids:
        active_id = next(
            (account["id"] for account in accounts if service == "chatgpt" and account["profile_dir"] == legacy_profile),
            accounts[0]["id"],
        )

    gemini_profile = str(settings.get("gemini_profile_dir", "")).strip()
    if not gemini_profile:
        gemini_profile = legacy_profile if service == "gemini" and legacy_profile else str(data_dir / "gemini_auto_profile")

    settings["chatgpt_accounts"] = accounts
    settings["active_chatgpt_account_id"] = active_id
    settings["gemini_profile_dir"] = gemini_profile
    normalize_gemini_accounts(settings, data_dir)
    return accounts


def get_active_chatgpt_account(settings: dict[str, Any], data_dir: Path) -> dict[str, str]:
    accounts = normalize_chatgpt_accounts(settings, data_dir)
    active_id = settings["active_chatgpt_account_id"]
    return next(account for account in accounts if account["id"] == active_id)


def validate_profiles(settings):
    """Resolve aliases without creating or moving profile directories."""
    from browser_profiles import effective_profile_dir
    for service in ("chatgpt", "gemini"):
        seen = {}
        for account in settings.get(service + "_accounts", []):
            path = Path(account["profile_dir"]).expanduser()
            for candidate in (path, effective_profile_dir(path)):
                key = os.path.normcase(str(Path(candidate).resolve()))
                other = seen.setdefault(key, account)
                if other["id"] != account["id"]:
                    raise ValueError(f"{service}: {other['name']} và {account['name']} dùng chung hồ sơ. "
                                     "Chọn tài khoản đã có hoặc đổi thư mục hồ sơ.")


def apply_form_settings(current: dict[str, Any], payload: Any, data_dir: Path) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise TypeError("settings payload must be an object")
    unknown = set(payload) - FORM_KEYS
    if unknown:
        raise ValueError(f"unsupported settings fields: {', '.join(sorted(unknown))}")
    for key in STRING_FORM_KEYS & payload.keys():
        value = payload[key]
        if not isinstance(value, str) or "\0" in value or len(value) > 32_768:
            raise ValueError(f"invalid value for {key}")
    for key in ("auto_next_enabled", "auto_account_fallback_enabled", "layout_consistency_enabled"):
        if key in payload and not isinstance(payload[key], bool):
            raise ValueError(f"invalid value for {key}")
    if payload.get("service", current.get("service")) not in {"chatgpt", "gemini"}:
        raise ValueError("service must be chatgpt or gemini")
    if payload.get("theme", current.get("theme")) not in {"system", "light", "dark"}:
        raise ValueError("theme must be system, light, or dark")
    if payload.get("language", current.get("language")) not in {"vi", "en"}:
        raise ValueError("language must be vi or en")

    updated = {**deepcopy(current), **payload}
    read_delays(updated)
    normalize_chatgpt_accounts(updated, data_dir)
    profile = str(payload.get("profile_dir", "")).strip()
    if updated["service"] == "chatgpt":
        account = get_active_chatgpt_account(updated, data_dir)
        if profile:
            account["profile_dir"] = profile
        updated["profile_dir"] = account["profile_dir"]
    else:
        if profile:
            active = next(a for a in updated["gemini_accounts"] if a["id"] == updated["active_gemini_account_id"])
            active["profile_dir"] = profile
            updated["gemini_profile_dir"] = profile
        updated["profile_dir"] = updated["gemini_profile_dir"]
    validate_profiles(updated)
    return updated


def build_process_launch(
    settings: dict[str, Any],
    mode: str,
    *,
    app_dir: Path | None = None,
    executable: str | None = None,
    frozen: bool | None = None,
    environ: Mapping[str, str] | None = None,
    os_name: str | None = None,
    data_dir: Path | None = None,
    settings_file: Path | None = None,
    session_id: str = "book-1",
) -> ProcessLaunch:
    if mode not in {"main", "retry", "force", "login"}:
        raise ValueError("unsupported run mode")
    app_dir = Path(app_dir or get_app_dir())
    executable = executable or sys.executable
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    os_name = os.name if os_name is None else os_name
    data_dir = Path(data_dir or get_data_dir(app_dir))
    normalize_chatgpt_accounts(settings, data_dir)
    service = settings.get("service", "chatgpt")
    profile = (
        get_active_chatgpt_account(settings, data_dir)["profile_dir"]
        if service == "chatgpt"
        else settings["gemini_profile_dir"]
    )
    validate_profiles(settings)
    settings["profile_dir"] = profile

    variant = "books34" if session_id in {"book-3", "book-4"} and service == "chatgpt" else "stable"
    env = dict(environ or os.environ)
    env["BATCH_BOOK_ID"] = session_id
    env.pop("BATCH_TRANSLATOR_WORKER_VARIANT", None)
    if variant == "books34":
        env["BATCH_TRANSLATOR_WORKER_VARIANT"] = variant
    # Never inherit a snapshot belonging to the process that launched this UI.
    env.pop("BATCH_TRANSLATOR_SETTINGS_FILE", None)
    # Desktop state controls this feature independently for each book.
    env.pop("BATCH_LAYOUT_PROFILE", None)
    if service == "chatgpt" and mode != "login" and settings.get("layout_consistency_enabled") is True:
        if settings_file is None or not settings_file.with_suffix(".layout.json").is_file():
            raise ValueError("Layout launch snapshot is not ready")
        env["BATCH_LAYOUT_PROFILE"] = str(settings_file.with_suffix(".layout.json").resolve())
    if settings_file is not None:
        env["BATCH_TRANSLATOR_SETTINGS_FILE"] = str(settings_file.resolve())
    env.update({
        "IMAGE_FOLDER": str(settings.get("image_folder", "")),
        "DOWNLOAD_FOLDER": str(settings.get("download_folder", "")),
        "PROFILE_DIR": profile,
        "BATCH_SIZE": str(settings.get("batch_size", "")),
        "START_FROM": str(settings.get("start_from", "")),
        "RUN_MODE": mode,
        "SERVICE": str(service),
        "AUTO_ACCOUNT_FALLBACK_ENABLED": "1" if settings.get("auto_account_fallback_enabled", True) else "0",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "PYTHONUNBUFFERED": "1",
    })
    browser_path = app_dir / "ms-playwright"
    if frozen or browser_path.exists():
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_path)
    if os_name == "nt":
        python_dir = Path(executable).resolve().parent
        dll_dirs = [app_dir, python_dir, python_dir / "DLLs"]
        env["PATH"] = os.pathsep.join([str(path) for path in dll_dirs if path.exists()] + [env.get("PATH", "")])

    script = "run_chatgpt_batch_books34.py" if variant == "books34" else "run_chatgpt_batch.py"
    command = [executable, "--worker"] if frozen else [executable, "-u", str(app_dir / script)]
    creationflags = subprocess_creationflags(os_name)
    return ProcessLaunch(command, str(app_dir), env, creationflags)


def subprocess_creationflags(os_name: str) -> int:
    import subprocess

    return subprocess.CREATE_NO_WINDOW if os_name == "nt" else 0
