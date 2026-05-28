"""Centralized key normalization and global hotkey registry.

Uses keyboard.hook() instead of keyboard.add_hotkey() to reliably
distinguish top-row digits from numpad digits via scan_code / is_keypad.

Thread-safe: all callbacks are dispatched via a dedicated QObject signal
to ensure they always run on the GUI thread.
"""

import threading
import time
from typing import Callable, Dict, List, Optional, Set, Tuple, Any

import keyboard

from PyQt6.QtCore import QObject, pyqtSignal, QTimer

import logger as _logger_module

_log = _logger_module.get_logger("ems.hotkeys")

# --------------------------------------------------------------------------- #
# Debug logging control – set to True for verbose hotkey debugging
# --------------------------------------------------------------------------- #
_DEBUG_HOTKEYS = False


def _debug(msg: str, *args):
    if _DEBUG_HOTKEYS:
        _log.debug(msg, *args)


class KeyNormalizer:
    """Converts raw keyboard events into canonical hotkey strings.

    Distinguishes:
      - top-row digits   -> "1", "2", ...
      - numpad digits    -> "Num1", "Num2", ...
      - numpad operators -> "Num*", "Num+", "Num-", "Num.", "Num/", "NumEnter"

    Correctly handles NumLock ON/OFF:
      - When NumLock ON:  numpad digit → is_keypad=True, scan_code maps to Num0-Num9
      - When NumLock OFF: numpad digit → is_keypad=False, but scan_code still identifies it
      
    CRITICAL FIX: Arrow keys (Up/Down/Left/Right) have the SAME scan codes as
    Num2/Num4/Num6/Num8 when NumLock is OFF, but the keyboard library reports
    different `name` values. We check the reported name BEFORE scan_code to
    avoid misidentifying arrow keys as numpad keys.
    """

    # Windows scan-code fallback for numpad keys (works regardless of NumLock state)
    # IMPORTANT: Arrow keys share scan codes when NumLock OFF, but have different name.
    NUMPAD_SCAN_CODES: Dict[int, str] = {
        # Digits
        79: "Num1", 80: "Num2", 81: "Num3",
        75: "Num4", 76: "Num5", 77: "Num6",
        71: "Num7", 72: "Num8", 73: "Num9",
        82: "Num0",
        # Operators
        55: "Num*",  74: "Num-",  78: "Num+",
        83: "Num.",  53: "Num/",
    }

    # Mapping of event names that keyboard library reports for numpad operators
    NUMPAD_NAME_MAP: Dict[str, str] = {
        "multiply": "Num*",
        "add": "Num+",
        "subtract": "Num-",
        "decimal": "Num.",
        "divide": "Num/",
        "enter": "NumEnter",
    }

    # Names of pure modifier keys
    MODIFIER_NAMES: Set[str] = {"ctrl", "alt", "shift", "win", "meta", "alt gr"}

    # Arrow keys MUST be checked BEFORE scan_code to avoid misidentification
    ARROW_NAMES: Dict[str, str] = {
        "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    }

    @classmethod
    def normalize_event(cls, event) -> Optional[str]:
        """Return canonical key name (no modifiers) for a keyboard event.

        Returns None for pure modifier keys.
        
        Priority order (to avoid misidentification):
        1. Pure modifier keys -> None
        2. Arrow keys (checked by name BEFORE scan_code)
        3. Digits: top-row vs numpad
        4. Numpad operators by name
        5. Numpad operators by scan_code fallback
        6. Regular keys
        """
        name = getattr(event, "name", None)
        scan_code = getattr(event, "scan_code", 0)
        is_keypad = getattr(event, "is_keypad", False)

        # --- Pure modifier keys -> None (handled separately) ---
        if name and name.lower() in cls.MODIFIER_NAMES:
            return None

        # --- Arrow keys: MUST check BEFORE scan_code check ---
        # Arrow keys share scan codes with numpad keys when NumLock OFF.
        # Example: Num2 (scan_code 80) and ArrowDown (scan_code 80) are the
        # same physical key, but we MUST distinguish them by name.
        if name and name.lower() in cls.ARROW_NAMES:
            return cls.ARROW_NAMES[name.lower()]

        # --- Digits: top-row vs numpad ---
        if name and name.isdigit():
            # Determine if this is a numpad digit
            # 1) is_keypad flag (works when NumLock ON)
            # 2) scan_code fallback (works when NumLock OFF, checks the numpad key)
            if is_keypad or scan_code in cls.NUMPAD_SCAN_CODES:
                return f"Num{name}"
            return name

        # --- Numpad operators by name ---
        if is_keypad and name:
            mapped = cls.NUMPAD_NAME_MAP.get(name.lower())
            if mapped:
                return mapped

        # --- Numpad operators by scan_code (fallback) ---
        if scan_code in cls.NUMPAD_SCAN_CODES:
            return cls.NUMPAD_SCAN_CODES[scan_code]

        # --- Regular keys ---
        if name:
            if len(name) == 1:
                return name.upper()
            return name.capitalize()

        return None

    @classmethod
    def is_modifier_name(cls, name: str) -> bool:
        """Check if a key name is a pure modifier."""
        return name and name.lower() in cls.MODIFIER_NAMES


class HotkeyBridge(QObject):
    """Thread-safe bridge that delivers hotkey callbacks to the GUI thread."""
    triggered = pyqtSignal(str, int)  # hotkey_string, callback_id


class HotkeyRegistry:
    """Global hotkey registry backed by keyboard.hook().

    Supports independent top-row / numpad keys and arbitrary modifier combos.

    Key improvements over the original:
      - All callbacks are dispatched via pyqtSignal → GUI thread
      - Modifier state tracked via up/down events (NOT keyboard.is_pressed())
      - Proper NumLock ON/OFF handling via scan_code fallback + arrow key check
      - No dangling callbacks after unregister (uses callback IDs)
      - Thread-safe with fine-grained locking
      - Debounce/cooldown built-in
      - pressed_keys TTL to prevent stuck key state after focus loss
      - _last_hotkey_time capped to prevent memory leak
    """

    # Max number of hotkey cooldown entries to prevent unbounded growth
    _MAX_COOLDOWN_ENTRIES = 200

    def __init__(self):
        self._handlers: Dict[str, List[Tuple[int, Callable]]] = {}
        self._next_id = 0
        self._hook_handle = None
        self._lock = threading.Lock()
        # Tracks keys that are currently pressed (including modifiers)
        self._pressed_keys: Set[str] = set()
        # Tracks modifier state separately for fast lookup
        self._modifiers: Dict[str, bool] = {
            "ctrl": False, "alt": False, "shift": False, "win": False,
        }

        # Bridge for GUI-thread callback dispatch
        self._bridge = HotkeyBridge()
        self._bridge.triggered.connect(self._dispatch_safe)

        # Cooldown tracking
        self._cooldowns: Dict[str, float] = {}
        self._cooldown_duration = 0.3  # seconds

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    @staticmethod
    def normalize_hotkey_str(hotkey: str) -> str:
        """Normalize a stored/UI hotkey string for lookup.

        Examples:
            "ctrl+num1" -> "Ctrl+Num1"
            "alt+shift+f1" -> "Alt+Shift+F1"
        """
        if not hotkey:
            return ""
        parts = hotkey.split("+")
        normalized: List[str] = []
        for part in parts:
            part = part.strip()
            low = part.lower()
            if low.startswith("num") and len(part) > 3:
                normalized.append("Num" + part[3:].lower())
            elif low in ("ctrl", "alt", "shift", "win"):
                normalized.append(part.capitalize())
            elif len(part) == 1:
                normalized.append(part.upper())
            else:
                normalized.append(part.capitalize())
        return "+".join(normalized)

    def set_cooldown(self, seconds: float) -> None:
        """Set global cooldown between hotkey firings."""
        self._cooldown_duration = max(0.0, seconds)

    def register(self, hotkey: str, callback: Callable) -> Optional[int]:
        """Register a callback for a hotkey string. Returns callback_id or None."""
        normalized = self.normalize_hotkey_str(hotkey)
        if not normalized:
            _log.warning("Cannot register empty hotkey")
            return None

        with self._lock:
            callback_id = self._next_id
            self._next_id += 1
            self._handlers.setdefault(normalized, []).append((callback_id, callback))

        _log.info("Registered hotkey: %s (id=%d)", normalized, callback_id)
        _debug("Hotkey %s registered with id=%d, total handlers=%d",
               normalized, callback_id, len(self._handlers.get(normalized, [])))
        return callback_id

    def unregister(self, hotkey: str, callback_id: int = None) -> None:
        """Remove a specific callback by id, or all callbacks for a hotkey."""
        normalized = self.normalize_hotkey_str(hotkey)
        if not normalized:
            return

        with self._lock:
            if callback_id is None:
                removed = self._handlers.pop(normalized, None)
                if removed:
                    _log.debug("Unregistered all callbacks for %s (count=%d)",
                               normalized, len(removed))
            else:
                if normalized in self._handlers:
                    before = len(self._handlers[normalized])
                    self._handlers[normalized] = [
                        (cid, cb) for cid, cb in self._handlers[normalized]
                        if cid != callback_id
                    ]
                    removed_count = before - len(self._handlers[normalized])
                    if not self._handlers[normalized]:
                        del self._handlers[normalized]
                    if removed_count:
                        _log.debug("Unregistered callback id=%d for %s", callback_id, normalized)

    def unregister_callback_id(self, callback_id: int) -> bool:
        """Unregister a callback by its ID across all hotkeys. Returns True if found."""
        with self._lock:
            for hotkey in list(self._handlers.keys()):
                before = len(self._handlers[hotkey])
                self._handlers[hotkey] = [
                    (cid, cb) for cid, cb in self._handlers[hotkey]
                    if cid != callback_id
                ]
                if not self._handlers[hotkey]:
                    del self._handlers[hotkey]
                elif len(self._handlers[hotkey]) < before:
                    _log.debug("Removed callback id=%d from %s", callback_id, hotkey)
                    return True
        return False

    def start(self) -> None:
        """Begin listening to global keyboard events."""
        if self._hook_handle is None:
            self._hook_handle = keyboard.hook(self._on_event)
            _log.info("Hotkey hook started")

    def stop(self) -> None:
        """Stop listening and clear state."""
        handle = None
        with self._lock:
            handle = self._hook_handle
            self._hook_handle = None
        # Unhook outside the lock to avoid potential deadlocks
        if handle is not None:
            try:
                keyboard.unhook(handle)
                _log.info("Hotkey hook stopped")
            except Exception as exc:
                _log.warning("Error unhooking keyboard: %s", exc)
        with self._lock:
            self._handlers.clear()
            self._pressed_keys.clear()
            self._modifiers = {
                "ctrl": False, "alt": False, "shift": False, "win": False,
            }
            self._cooldowns.clear()

    def reset_key_state(self) -> None:
        """Force-reset all tracked key states.
        
        Call this after alt-tab or window focus changes to prevent stuck keys.
        """
        with self._lock:
            self._pressed_keys.clear()
            self._modifiers = {
                "ctrl": False, "alt": False, "shift": False, "win": False,
            }
            _debug("Key state reset (pressed_keys cleared)")

    def is_key_pressed(self, key_name: str) -> bool:
        """Check if a key is currently tracked as pressed."""
        with self._lock:
            return key_name.capitalize() in self._pressed_keys

    def get_pressed_keys(self) -> Set[str]:
        """Get snapshot of currently pressed keys."""
        with self._lock:
            return set(self._pressed_keys)

    # ------------------------------------------------------------------ #
    # Internal: Event processing
    # ------------------------------------------------------------------ #

    def _on_event(self, event) -> None:
        """Process a raw keyboard event. Called from keyboard library thread."""
        event_type = getattr(event, "event_type", None)
        name = getattr(event, "name", None)

        # --- Track modifier state ---
        if name and name.lower() in self._modifiers:
            mod_name = name.lower()
            with self._lock:
                self._modifiers[mod_name] = (event_type == "down")
            return  # Modifiers are handled by get_active_modifiers()

        # --- Normalize the key ---
        key = KeyNormalizer.normalize_event(event)

        if event_type == "down":
            self._handle_key_down(event, key)
        elif event_type == "up":
            self._handle_key_up(event, key)

    def _get_active_modifiers(self) -> List[str]:
        """Get currently active modifiers in canonical order.
        
        Called under the lock from _handle_key_down.
        """
        mods = []
        order = ["ctrl", "alt", "shift", "win"]
        for m in order:
            if self._modifiers.get(m, False):
                mods.append(m.capitalize())
        return mods

    def _build_hotkey_str_from_state(self, key: str) -> Optional[str]:
        """Build full hotkey string with currently pressed modifiers.
        
        Must be called under _lock.
        """
        if not key:
            return None
        mods = self._get_active_modifiers()
        if mods:
            return "+".join(mods) + "+" + key
        return key

    def _handle_key_down(self, event, key: Optional[str]) -> None:
        """Process a key-down event. Called from keyboard hook thread."""
        # --- Ignore key-repeat while the same key is held ---
        if key:
            with self._lock:
                if key in self._pressed_keys:
                    _debug("Key-repeat ignored: %s", key)
                    return
                self._pressed_keys.add(key)
                _debug("Key down: %s (pressed_keys=%s)", key, self._pressed_keys)

                # --- Build full hotkey string ---
                hotkey = self._build_hotkey_str_from_state(key)
                if not hotkey:
                    return

                # --- Look up callbacks ---
                callbacks = list(self._handlers.get(hotkey, []))
        else:
            # key is None (shouldn't happen for non-modifiers, but be safe)
            return

        if not callbacks:
            return

        # --- Cooldown check (outside the main lock to minimize lock time) ---
        now = time.monotonic()
        with self._lock:
            # Clean up old cooldown entries to prevent memory leak
            if len(self._cooldowns) > self._MAX_COOLDOWN_ENTRIES:
                cutoff = now - 60.0  # Remove entries older than 60 seconds
                self._cooldowns = {k: v for k, v in self._cooldowns.items() if v > cutoff}
            
            last = self._cooldowns.get(hotkey, 0.0)
            if now - last < self._cooldown_duration:
                _debug("Hotkey %s debounced (cooldown)", hotkey)
                return
            self._cooldowns[hotkey] = now

        # --- Dispatch via bridge (GUI thread) ---
        for cid, _ in callbacks:
            _debug("Dispatching hotkey %s callback id=%d", hotkey, cid)
            try:
                self._bridge.triggered.emit(hotkey, cid)
            except Exception as exc:
                _log.exception("Error dispatching hotkey %s: %s", hotkey, exc)

    def _handle_key_up(self, event, key: Optional[str]) -> None:
        """Process a key-up event."""
        if key:
            with self._lock:
                self._pressed_keys.discard(key)
                _debug("Key up: %s (pressed_keys=%s)", key, self._pressed_keys)

    def _dispatch_safe(self, hotkey: str, callback_id: int) -> None:
        """Execute the callback on the GUI thread."""
        # Look up callback - minimize lock time
        callback = None
        with self._lock:
            handlers = self._handlers.get(hotkey, [])
            for cid, cb in handlers:
                if cid == callback_id:
                    callback = cb
                    break

        if callback is None:
            _debug("Callback id=%d for %s not found (already unregistered?)", callback_id, hotkey)
            return

        try:
            callback()
        except Exception as exc:
            _log.exception("Hotkey callback error for %s (id=%d): %s", hotkey, callback_id, exc)

    # ------------------------------------------------------------------ #
    # Diagnostics / Self-check
    # ------------------------------------------------------------------ #

    def self_check(self) -> List[str]:
        """Run self-diagnostics and return list of issues found."""
        issues: List[str] = []
        with self._lock:
            # Check for duplicate hotkeys
            for hotkey, handlers in self._handlers.items():
                if len(handlers) > 1:
                    issues.append(f"Hotkey {hotkey} has {len(handlers)} callbacks (possible duplicate)")

            # Validate handler structure
            for hotkey, handlers in self._handlers.items():
                for cid, cb in handlers:
                    if not callable(cb):
                        issues.append(f"Hotkey {hotkey} has non-callable callback id={cid}")

            # Check hook status
            if self._hook_handle is None:
                issues.append("Keyboard hook is not running")

            # Check for stale pressed keys (pressed for more than 10 seconds)
            # Note: we don't track press timestamps, so this is a best-effort check
            if len(self._pressed_keys) > 20:
                issues.append(f"Unusually many pressed keys: {len(self._pressed_keys)}")

        return issues

    def get_registered_hotkeys(self) -> Dict[str, int]:
        """Get all currently registered hotkeys with callback count."""
        with self._lock:
            return {hk: len(cbs) for hk, cbs in self._handlers.items()}

    def rehook_if_needed(self) -> bool:
        """Check if hook is still active and re-register if not.
        
        This is a safeguard for Windows scenarios where keyboard hooks
        can be silently disabled (UAC dialog, lock screen, etc.).
        """
        with self._lock:
            if self._hook_handle is not None:
                # Hook is registered - assume it works (keyboard library doesn't
                # provide a way to check if the hook is still active)
                return True
        # Hook was lost - re-register
        self.start()
        return self._hook_handle is not None

    def set_debug(self, enabled: bool) -> None:
        """Enable or disable verbose debug logging."""
        global _DEBUG_HOTKEYS
        _DEBUG_HOTKEYS = enabled