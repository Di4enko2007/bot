"""Хранилище данных EMS Assistant."""
import json
import os
import sys
import re
from datetime import datetime
from pathlib import Path
from threading import Lock

from optimizer import (
    FileCache, file_cache as _shared_cache,
    DelayedSave, is_valid_png,
)

import logger as _logger_module

_log = _logger_module.get_logger("ems.storage")

# ----------------------------------------------------------------------
# Глобальный переключатель локации
# ----------------------------------------------------------------------
CURRENT_AREA = "city"   # Возможные значения: "city" | "other"

def set_current_area(area: str) -> None:
    global CURRENT_AREA
    if area not in ("city", "other"):
        raise ValueError('area must be "city" or "other"')
    CURRENT_AREA = area


def get_folder_key_for_rule(rule_id: str) -> str:
    base_key = RULE_TO_FOLDER_KEY[rule_id]
    if base_key.endswith("_city") or base_key.endswith("_other"):
        if CURRENT_AREA == "other" and base_key.endswith("_city"):
            return base_key.replace("_city", "_other")
        if CURRENT_AREA == "city" and base_key.endswith("_other"):
            return base_key.replace("_other", "_city")
        return base_key
    return base_key


_APP_DIR = Path(__file__).resolve().parent
_DATA_PARENT = _APP_DIR.parent / "data.json"
_DATA_LOCAL = _APP_DIR / "data.json"
# Если в корне проекта есть data.json — используем его (там обычно пути к папкам Отчёт)
DATA_FILE = _DATA_PARENT if _DATA_PARENT.is_file() else _DATA_LOCAL

# Глобальный DelayedSave (лениво инициализируется)
_save_delayer: DelayedSave | None = None
_save_delayer_ready = False
_latest_data_ref = [None]  # type: list[dict | None]

def _init_save_delayer() -> None:
    """Инициализирует глобальный DelayedSave."""
    global _save_delayer, _save_delayer_ready
    if _save_delayer_ready:
        return
    try:
        from PyQt6.QtCore import QCoreApplication
        if QCoreApplication.instance() is None:
            return
    except Exception:
        return
    _save_delayer = DelayedSave(lambda: _do_real_save(_latest_data_ref[0]), delay_ms=800)
    _save_delayer_ready = True


def get_save_delayer() -> DelayedSave | None:
    _init_save_delayer()
    return _save_delayer


def set_save_delayer_real_save(save_func) -> None:
    _init_save_delayer()
    if _save_delayer is not None:
        _save_delayer._save_func = save_func


DEFAULT_DATA = {
    "total_points": 0,
    "logs": [],
    "screenshot_types": [
        {
            "id": "tablets",
            "name": "Таблетки",
            "icon": "💊",
            "folders": [],
            "filename_template": "таблетка {{number}}",
            "hotkey": "F1",
            "counter": 0,
        },
        {
            "id": "vaccines",
            "name": "Вакцины",
            "icon": "💉",
            "folders": [],
            "filename_template": "вакцина {{number}}",
            "hotkey": "F2",
            "counter": 0,
        },
        {
            "id": "pmp_city",
            "name": "ПМП (город)",
            "icon": "➕",
            "folders": [],
            "filename_template": "пмп город {{number}}",
            "hotkey": "F3",
            "counter": 0,
        },
        {
            "id": "pmp_district",
            "name": "ПМП (округ)",
            "icon": "➕",
            "folders": [],
            "filename_template": "пмп округ {{number}}",
            "hotkey": "F4",
            "counter": 0,
        },
        {
            "id": "med_help",
            "name": "Мед. справки",
            "icon": "📄",
            "folders": [],
            "filename_template": "мед справка {{number}}",
            "hotkey": "F5",
            "counter": 0,
        },
    ],
    "binder_profiles": {
        "Основной профиль": [
            {"name": "/do Таблетка передана пациенту", "description": "Лечение таблеткой", "text": "/do Таблетка передана пациенту", "hotkey": "F1", "delay": 0, "notify": True},
            {"name": "/me Достал из сумки мед. препарат", "description": "Действие отыгровки", "text": "/me Достал из сумки мед. препарат", "hotkey": "F2", "delay": 0, "notify": True},
            {"name": "/do Вакцина в руках", "description": "Выдача вакцины", "text": "/do Вакцина в руках", "hotkey": "F3", "delay": 0, "notify": True},
            {"name": "/me Сделал укол пациенту", "description": "Укол пациенту", "text": "/me Сделал укол пациенту", "hotkey": "F4", "delay": 0, "notify": True},
            {"name": "/do ПМП оказана", "description": "Оказание ПМП", "text": "/do ПМП оказана", "hotkey": "F5", "delay": 0, "notify": True},
        ]
    },
    "active_profile": "Основной профиль",
    "system_active": True,
    "settings": {
        "autonumber": True,
        "default_filename": "{{name}} ({{number}})",
        "image_format": "PNG",
        "image_quality": "Высокое",
        "next_goal": 300,
        "location_mode": "city",
        "area_modes": {
            "tablets": "city",
            "vaccines": "city",
            "medcard": "city",
        },
    },
    "point_rules": [
        {"id": "tablets_city", "name": "Выдача таблеток в больницу города", "points": 1},
        {"id": "tablets_other", "name": "Выдача таблеток в больницах Сэнди Шорс / Палето Бэй", "points": 2},
        {"id": "vaccines_city", "name": "Выдача вакцины в городе", "points": 3},
        {"id": "vaccines_other", "name": "Выдача вакцины в Сэнди Шорс / Палето Бэй", "points": 5},
        {"id": "pmp_city", "name": "Оказание ПМП в городе", "points": 4},
        {"id": "pmp_city_night", "name": "Оказание ПМП в городе ночью (с 22:00 до 6:00)", "points": 6},
        {"id": "pmp_blaine", "name": "Оказание ПМП в округе Блейн", "points": 5},
        {"id": "pmp_blaine_night", "name": "Оказание ПМП ночью в округе Блейн (с 22:00 до 6:00)", "points": 7},
        {"id": "cert_city", "name": "Выдача мед. справок в Городе/Сендике", "points": 3},
        {"id": "cert_other", "name": "Выдача мед. справок в Палето", "points": 4},
    ],
}

# Памятка баллов: действие -> баллы
POINT_RULES = [
    {"id": "tablets_city", "name": "Выдача таблеток в больницу города", "points": 1},
    {"id": "tablets_other", "name": "Выдача таблеток в больницах Сэнди Шорс / Палето Бэй", "points": 2},
    {"id": "vaccines_city", "name": "Выдача вакцины в городе", "points": 3},
    {"id": "vaccines_other", "name": "Выдача вакцины в Сэнди Шорс / Палето Бэй", "points": 5},
    {"id": "pmp_city", "name": "Оказание ПМП в городе", "points": 4},
    {"id": "pmp_city_night", "name": "Оказание ПМП в городе ночью (с 22:00 до 6:00)", "points": 6},
    {"id": "pmp_blaine", "name": "Оказание ПМП в округе Блейн", "points": 5},
    {"id": "pmp_blaine_night", "name": "Оказание ПМП ночью в округе Блейн (с 22:00 до 6:00)", "points": 7},
    {"id": "cert_city", "name": "Выдача мед. справок в Городе/Сендике", "points": 3},
    {"id": "cert_other", "name": "Выдача мед. справок в Палето", "points": 4},
]

# =====================
# Конфигурация папок скриншотов
# =====================

def get_app_dir() -> Path:
    """Директория приложения с учётом PyInstaller / EXE."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent


APP_DIR = get_app_dir()

# Папки со скриншотами (по умолчанию — рядом с приложением)
SCREENSHOT_FOLDERS = {
    "pmp_city": {
        "name": "ПМП (город)",
        "folder": APP_DIR / "город",
        "prefix": "пмп город",
        "prefix_after22": "пмп город после 22",
        "use_parentheses": False,
        "day_points": 4,
        "night_points": 6,
    },
    "pmp_blaine": {
        "name": "ПМП (сендик)",
        "folder": APP_DIR / "сендик",
        "prefix": "пмп сендик",
        "prefix_after22": "пмп сендик после 22",
        "use_parentheses": False,
        "day_points": 5,
        "night_points": 7,
    },
    "vaccines_city": {
        "name": "Вакцины (город)",
        "folder": APP_DIR / "вакцина" / "город",
        "prefix": "вакцина город",
        "use_parentheses": False,
        "points": 3,
    },
    "vaccines_other": {
        "name": "Вакцины (сендик)",
        "folder": APP_DIR / "вакцина" / "сендик",
        "prefix": "вакцина сендик",
        "use_parentheses": False,
        "points": 5,
    },
    "tablets_city": {
        "name": "Таблетки (город)",
        "folder": APP_DIR / "таблетки" / "город",
        "prefix": "таблетки город",
        "use_parentheses": False,
        "points": 1,
    },
    "tablets_other": {
        "name": "Таблетки (сендик)",
        "folder": APP_DIR / "таблетки" / "сендик",
        "prefix": "таблетки сендик",
        "use_parentheses": False,
        "points": 2,
    },
    "medcard_city": {
        "name": "Мед. справки (город)",
        "folder": APP_DIR / "медкарта" / "город",
        "subfolders": ["физическая", "психическая"],
        "prefix": "медкарта город",
        "use_parentheses": False,
        "points": 3,
    },
    "medcard_other": {
        "name": "Мед. справки (сендик)",
        "folder": APP_DIR / "медкарта" / "сендик",
        "subfolders": ["физическая", "психическая"],
        "prefix": "медкарта сендик",
        "use_parentheses": False,
        "points": 4,
    },
}

# Маппинг rule_id -> ключ в SCREENSHOT_FOLDERS
RULE_TO_FOLDER_KEY = {
    "tablets_city": "tablets_city",
    "tablets_other": "tablets_other",
    "vaccines_city": "vaccines_city",
    "vaccines_other": "vaccines_other",
    "pmp_city": "pmp_city",
    "pmp_city_night": "pmp_city",
    "pmp_blaine": "pmp_blaine",
    "pmp_blaine_night": "pmp_blaine",
    "cert_city": "medcard_city",
    "cert_other": "medcard_other",
}

# Ключи папок для типов, зависящих от переключателя «Город / Сендик»
AREA_FOLDER_KEYS = {
    "tablets": {"city": "tablets_city", "other": "tablets_other"},
    "vaccines": {"city": "vaccines_city", "other": "vaccines_other"},
    "medcard": {"city": "medcard_city", "other": "medcard_other"},
}

_AREA_ID_MAP = {
    "tablets": "tablets",
    "vaccines": "vaccines",
    "med_help": "medcard",
}

DEFAULT_AREA_MODES = {
    "tablets": "city",
    "vaccines": "city",
    "medcard": "city",
}

FIXED_STORAGE_KEYS = {
    "pmp_city": "pmp_city",
    "pmp_blaine": "pmp_blaine",
}


def get_location_mode(data: dict) -> str:
    mode = data.get("settings", {}).get("location_mode", "city")
    return mode if mode in ("city", "other") else "city"


def sync_location_mode(data: dict) -> None:
    set_current_area(get_location_mode(data))


def get_point_rules(data: dict) -> list[dict]:
    rules = data.get("point_rules")
    if rules and isinstance(rules, list):
        return rules
    return POINT_RULES


def get_area_mode(data: dict, area: str) -> str:
    modes = data.get("settings", {}).get("area_modes", {})
    mode = modes.get(area)
    if mode in ("city", "other"):
        return mode
    return get_location_mode(data)


def set_area_mode(data: dict, area: str, mode: str) -> None:
    data.setdefault("settings", {})
    data["settings"].setdefault("area_modes", DEFAULT_AREA_MODES.copy())
    if mode in ("city", "other"):
        data["settings"]["area_modes"][area] = mode


def get_area_for_screenshot_type(st: dict) -> str | None:
    type_id = st.get("id")
    if type_id in _AREA_ID_MAP:
        return _AREA_ID_MAP[type_id]
    area_keys = st.get("area_keys") or {}
    if not area_keys:
        return None
    city_key = area_keys.get("city")
    for area, mapping in AREA_FOLDER_KEYS.items():
        if mapping.get("city") == city_key:
            return area
    return None


def get_screenshot_location_mode(data: dict, st: dict) -> str:
    area = get_area_for_screenshot_type(st)
    if area:
        return get_area_mode(data, area)
    return get_location_mode(data)


def folder_cfg_for_key(storage_key: str) -> dict | None:
    return SCREENSHOT_FOLDERS.get(storage_key)


def default_folder_path(storage_key: str) -> Path | None:
    cfg = folder_cfg_for_key(storage_key)
    return Path(cfg["folder"]) if cfg else None


def resolve_filename_template(screenshot_type: dict, location_mode: str) -> str:
    """Шаблон имени файла с учётом ветки город / сендик."""
    area_templates = screenshot_type.get("area_filename_templates") or {}
    if screenshot_type.get("area_keys"):
        template = area_templates.get(location_mode) or area_templates.get("city")
        if template:
            return template.strip()
    return (screenshot_type.get("filename_template") or "{{name}}").strip()


def base_name_from_template(template: str, type_name: str) -> str:
    base = template.replace("{{name}}", type_name).strip()
    base = base.replace("{{number}}", "").replace("(number)", "").replace("{number}", "").strip()
    if base.lower().endswith(".png"):
        base = base[:-4].strip()
    return base


def resolve_screenshot_folder(screenshot_type: dict, location_mode: str) -> tuple[Path | None, str | None, dict | None]:
    """Возвращает (папка, storage_key, конфиг) для сохранения скриншота."""
    custom_folders = screenshot_type.get("folders") or []
    area_folders = screenshot_type.get("area_folders") or {}

    storage_key = screenshot_type.get("storage_key")
    if storage_key:
        cfg = folder_cfg_for_key(storage_key)
        if custom_folders:
            return Path(custom_folders[0]), storage_key, cfg
        if cfg:
            return Path(cfg["folder"]), storage_key, cfg

    area_keys = screenshot_type.get("area_keys") or {}
    if area_keys:
        storage_key = area_keys.get(location_mode) or area_keys.get("city")
        custom = area_folders.get(location_mode) or area_folders.get("city")
        if custom:
            cfg = folder_cfg_for_key(storage_key) if storage_key else None
            return Path(custom), storage_key, cfg
        if storage_key:
            cfg = folder_cfg_for_key(storage_key)
            if cfg:
                return Path(cfg["folder"]), storage_key, cfg

    choice_options = screenshot_type.get("choice_options") or {}
    if choice_options:
        active = screenshot_type.get("active_choice")
        if active in SCREENSHOT_FOLDERS:
            storage_key = active
        elif active:
            storage_key = choice_options.get(active)
        else:
            storage_key = next(iter(choice_options.values()), None)
        if storage_key:
            cfg = folder_cfg_for_key(storage_key)
            if cfg:
                return Path(cfg["folder"]), storage_key, cfg

    folders = screenshot_type.get("folders") or []
    if folders:
        return Path(folders[0]), None, None
    return None, None, None


def _guess_area_keys(st: dict) -> dict | None:
    name = (st.get("name") or "").lower()
    if "таблет" in name:
        return AREA_FOLDER_KEYS["tablets"]
    if "вакцин" in name:
        return AREA_FOLDER_KEYS["vaccines"]
    if "медкарт" in name or "справк" in name:
        return AREA_FOLDER_KEYS["medcard"]
    return None


def _guess_storage_key(st: dict) -> str | None:
    name = (st.get("name") or "").lower()
    if "пмп" in name and ("сендик" in name or "палето" in name or "округ" in name):
        return "pmp_blaine"
    if "пмп" in name and "город" in name:
        return "pmp_city"
    return None


def _default_area_filename_templates(st: dict) -> dict:
    base = (st.get("filename_template") or st.get("name") or "скриншот").strip()
    for tag in ("{{number}}", "{number}", "(number)", "{{name}}", "{name}", "{}"):
        base = base.replace(tag, "").strip()
    return {"city": base, "other": base}


def migrate_logs_remove_date(data: dict) -> None:
    """Удаляет поле date из всех существующих логов."""
    for log in data.get("logs", []):
        log.pop("date", None)


def migrate_screenshot_types(data: dict) -> None:
    """Добавляет area_keys / storage_key для существующих типов из data.json."""
    for st in data.get("screenshot_types", []):
        if not st.get("area_keys") and not st.get("storage_key"):
            area = _guess_area_keys(st)
            if area:
                st["area_keys"] = area
            else:
                fixed = _guess_storage_key(st)
                if fixed:
                    st["storage_key"] = fixed
        if st.get("area_keys") and not st.get("area_filename_templates"):
            st["area_filename_templates"] = _default_area_filename_templates(st)
        if st.get("area_filename_templates"):
            tpls = st["area_filename_templates"]
            city_tpl = tpls.get("city", "").strip()
            other_tpl = tpls.get("other", "").strip()
            # убрать суффиксы " сендик", "{} сендик" и т.д. из other
            for tag in ("{{number}}", "{number}", "(number)", "{{name}}", "{name}", "{}"):
                city_tpl = city_tpl.replace(tag, "").strip()
                other_tpl = other_tpl.replace(tag, "").strip()
            tpls["city"] = city_tpl
            tpls["other"] = other_tpl


def load_data():
    if DATA_FILE.exists():
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            # merge defaults for missing keys
            for k, v in DEFAULT_DATA.items():
                if k not in data:
                    data[k] = v
            # обновляем названия правил из дефолтов (сохраняем пользовательские баллы)
            default_rules = {r["id"]: r for r in DEFAULT_DATA.get("point_rules", [])}
            for rule in data.get("point_rules", []):
                if rule["id"] in default_rules:
                    rule["name"] = default_rules[rule["id"]]["name"]
            data.setdefault("settings", {})
            data["settings"].setdefault("location_mode", "city")
            data["settings"].setdefault("area_modes", DEFAULT_AREA_MODES.copy())
            migrate_logs_remove_date(data)
            migrate_screenshot_types(data)
            sync_location_mode(data)
            return data
        except Exception:
            pass
    data = json.loads(json.dumps(DEFAULT_DATA))
    data.setdefault("settings", {})
    data["settings"].setdefault("location_mode", "city")
    data["settings"].setdefault("area_modes", DEFAULT_AREA_MODES.copy())
    data.setdefault("point_rules", json.loads(json.dumps(DEFAULT_DATA["point_rules"])))
    migrate_logs_remove_date(data)
    migrate_screenshot_types(data)
    sync_location_mode(data)
    return data


# =========================================================================
# OPTIMIZED: Отложенное сохранение через DelayedSave
# =========================================================================

_real_save_func = None

def _do_real_save(data) -> None:
    """Реальная запись data.json на диск (atomic: temp -> replace)."""
    if data is None:
        return
    try:
        tmp_path = DATA_FILE.with_suffix(".json.tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(str(tmp_path), str(DATA_FILE))
    except Exception as exc:
        _log.error("Failed to save data.json: %s", exc)


def save_data(data) -> None:
    """Сохранить данные. Использует DelayedSave для дебаунса.

    Если save_data вызывается часто (например при каждом скриншоте),
    реальная запись произойдёт через 800 мс после последнего вызова.
    """
    _latest_data_ref[0] = data
    delayer = get_save_delayer()
    if delayer is not None:
        delayer.request()
    else:
        _do_real_save(data)


def flush_delayed_save() -> None:
    """Немедленно выполнить отложенное сохранение."""
    delayer = get_save_delayer()
    if delayer is not None:
        delayer.flush()


def save_data_delayed(data) -> None:
    """Асинхронная версия save_data с дебаунсом.

    Вызывайте эту функцию вместо save_data, когда не критично
    мгновенно записать данные на диск (например, после скриншота).
    """
    save_data(data)


def rule_for_storage_key(data: dict, storage_key: str) -> dict | None:
    """Правило баллов для сохранённого скриншота (день/ночь для ПМП)."""
    if not storage_key:
        return None
    if storage_key == "pmp_city":
        rule_id = "pmp_city_night" if is_night() else "pmp_city"
    elif storage_key == "pmp_blaine":
        rule_id = "pmp_blaine_night" if is_night() else "pmp_blaine"
    elif storage_key == "medcard_city":
        rule_id = "cert_city"
    elif storage_key == "medcard_other":
        rule_id = "cert_other"
    else:
        rule_id = storage_key
    for rule in get_point_rules(data):
        if rule["id"] == rule_id:
            return rule
    return None


def add_log(data, action_name, points, icon="📋", rule_id=None):
    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "action": action_name,
        "points": points,
        "icon": icon,
        "rule_id": rule_id,
    }
    logs = data.get("logs", [])
    logs.insert(0, entry)
    # Ограничиваем размер логов (сохраняем последние 500)
    if len(logs) > 500:
        logs[:] = logs[:500]
    data["total_points"] = data.get("total_points", 0) + points
    save_data(data)
    return entry


def is_night():
    h = datetime.now().hour
    return h >= 22 or h < 6


# =====================
# Подсчёт скриншотов по папкам
# =====================

NIGHT_RULE_IDS = frozenset({"pmp_city_night", "pmp_blaine_night"})


def _screenshot_patterns(base_name: str) -> list[re.Pattern]:
    escaped = re.escape(base_name.strip())
    return [
        re.compile(rf"^{escaped}\s*\(\d+\)\.png$", re.IGNORECASE),
        re.compile(rf"^{escaped}\s+(\d+)\.png$", re.IGNORECASE),
    ]


def _matches_screenshot(filename: str, base_name: str) -> bool:
    if not base_name:
        return False
    return any(p.match(filename) for p in _screenshot_patterns(base_name))


def find_screenshot_type_for_key(data: dict, storage_key: str) -> tuple[dict | None, str | None]:
    for st in data.get("screenshot_types", []):
        if st.get("storage_key") == storage_key:
            return st, None
        area_keys = st.get("area_keys") or {}
        for mode, key in area_keys.items():
            if key == storage_key:
                return st, mode
    return None, None


def resolve_folder_for_rule(data: dict, rule_id: str) -> Path | None:
    storage_key = RULE_TO_FOLDER_KEY.get(rule_id)
    if not storage_key:
        return None
    st, mode = find_screenshot_type_for_key(data, storage_key)
    if st:
        location_mode = mode or get_location_mode(data)
        folder, _, _ = resolve_screenshot_folder(st, location_mode)
        return folder
    cfg = folder_cfg_for_key(storage_key)
    if cfg:
        return Path(cfg["folder"])
    return None


def base_name_for_rule(data: dict, rule_id: str) -> str:
    storage_key = RULE_TO_FOLDER_KEY.get(rule_id)
    if not storage_key:
        return ""
    st, mode = find_screenshot_type_for_key(data, storage_key)
    if st:
        if mode:
            templates = st.get("area_filename_templates") or {}
            tpl = templates.get(mode) or templates.get("city") or st.get("filename_template", "")
        else:
            tpl = st.get("filename_template", "")
        base = base_name_from_template(tpl, st["name"])
    else:
        cfg = folder_cfg_for_key(storage_key) or {}
        if rule_id in NIGHT_RULE_IDS and cfg.get("prefix_after22"):
            base = cfg["prefix_after22"]
        else:
            base = cfg.get("prefix", "")
    if rule_id in NIGHT_RULE_IDS and "22" not in base.lower():
        base = f"{base} после 22"
    return base.strip()


def iter_screenshot_files(folder: Path, base_name: str):
    """Перебирает PNG-файлы скриншотов с заданным базовым именем (в папке и подпапках)."""
    if not folder or not folder.is_dir() or not base_name:
        return
    seen: set[str] = set()

    def scan_dir(directory: Path, names: list[str]):
        if not directory.is_dir():
            return
        for path in directory.glob("*.png"):
            key = str(path.resolve())
            if key in seen:
                continue
            # Проверяем, что PNG не битый
            if not is_valid_png(path):
                continue
            if any(_matches_screenshot(path.name, name) for name in names):
                seen.add(key)
                yield path
        for sub in directory.iterdir():
            if sub.is_dir():
                yield from scan_dir(sub, names + [f"{base_name} {sub.name}"])

    yield from scan_dir(folder, [base_name])


# =========================================================================
# OPTIMIZED: count_screenshots_in_folder с FileCache
# =========================================================================

def count_screenshots_in_folder(folder: Path | None, base_name: str) -> int:
    if folder is None:
        return 0
    # Пытаемся достать из кеша
    folder_key = f"{folder.resolve()}:{base_name}"
    cached = _shared_cache.get_stats(folder_key)
    if cached is not None:
        return cached[0]
    # Сканируем
    count = sum(1 for _ in iter_screenshot_files(folder, base_name))
    pts = 0  # points вычисляются на уровне calculate_file_stats
    _shared_cache.set_stats(folder_key, folder, count, pts)
    return count


def count_screenshots_today_in_folder(folder: Path | None, base_name: str) -> int:
    if folder is None:
        return 0
    today = datetime.now().date()
    count = 0
    for path in iter_screenshot_files(folder, base_name):
        try:
            if datetime.fromtimestamp(path.stat().st_mtime).date() == today:
                count += 1
        except OSError:
            continue
    return count


def count_files_for_rule(data: dict, rule_id: str) -> int:
    folder = resolve_folder_for_rule(data, rule_id)
    base_name = base_name_for_rule(data, rule_id)
    return count_screenshots_in_folder(folder, base_name)


def count_files_today_for_rule(data: dict, rule_id: str) -> int:
    folder = resolve_folder_for_rule(data, rule_id)
    base_name = base_name_for_rule(data, rule_id)
    return count_screenshots_today_in_folder(folder, base_name)


# =========================================================================
# OPTIMIZED: calculate_file_stats с гибридным кешем
# =========================================================================

def calculate_file_stats(data: dict | None = None) -> dict:
    """
    Статистика по point_rules с использованием FileCache.

    Полный пересчёт делается только при запуске или при invalidate кеша.
    """
    if data is None:
        data = load_data()

    rules = get_point_rules(data)
    categories = []
    total_files = 0
    total_points = 0

    for rule in rules:
        folder = resolve_folder_for_rule(data, rule["id"])
        base_name = base_name_for_rule(data, rule["id"])
        # Используем кешированный подсчёт
        count = count_files_for_rule(data, rule["id"])
        pts = count * rule["points"]
        categories.append({
            "rule_id": rule["id"],
            "name": rule["name"],
            "count": count,
            "points_per": rule["points"],
            "points": pts,
        })
        total_files += count
        total_points += pts

    return {
        "total_files": total_files,
        "total_points": total_points,
        "categories": categories,
        "by_rule": {c["rule_id"]: c for c in categories},
    }


def get_today_totals(data: dict | None = None) -> dict:
    """Скриншоты за сегодня (по дате изменения файла) с разбивкой по правилам."""
    if data is None:
        data = load_data()
    today_files = 0
    today_points = 0
    by_rule = {}
    rules = get_point_rules(data)

    for rule in rules:
        count = count_files_today_for_rule(data, rule["id"])
        if count <= 0:
            continue
        pts = count * rule["points"]
        by_rule[rule["id"]] = {
            "count": count,
            "points": pts,
            "name": rule["name"],
            "points_per": rule["points"],
        }
        today_files += count
        today_points += pts

    return {
        "total_files": today_files,
        "total_points": today_points,
        "by_rule": by_rule,
        "by_folder": by_rule,
    }


def invalidate_stats_cache() -> None:
    """Сбросить весь кеш статистики (при изменении папок/location_mode)."""
    _shared_cache.invalidate_all()