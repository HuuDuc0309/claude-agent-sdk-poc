"""Dev helper: dump the installed Claude Agent SDK API surface.

Run:  .\.venv\Scripts\python.exe tools\dump_api.py
Kept in the repo as a reference for the SDK version actually installed.
"""

import dataclasses
import inspect

import claude_agent_sdk as s

NAMES = [
    "ClaudeAgentOptions",
    "SystemMessage",
    "SystemInitData",
    "AssistantMessage",
    "UserMessage",
    "ResultMessage",
    "StreamEvent",
    "TextBlock",
    "ThinkingBlock",
    "ToolUseBlock",
    "ToolResultBlock",
    "PermissionResultAllow",
    "PermissionResultDeny",
    "ToolPermissionContext",
    "HookMatcher",
    "ClaudeSDKClient",
]


def dump_dataclass(name: str) -> None:
    obj = getattr(s, name)
    print("=" * 20, name)
    if not dataclasses.is_dataclass(obj):
        print("  (not a dataclass)")
        return
    for f in dataclasses.fields(obj):
        if f.default is not dataclasses.MISSING:
            default = repr(f.default)
        elif f.default_factory is not dataclasses.MISSING:  # type: ignore[misc]
            default = f"factory:{getattr(f.default_factory, '__name__', f.default_factory)}"
        else:
            default = "<required>"
        print(f"  {f.name}: {f.type!s} = {default}")


for n in NAMES:
    dump_dataclass(n)

print("=" * 20, "ClaudeSDKClient methods")
for m, fn in inspect.getmembers(s.ClaudeSDKClient, predicate=inspect.isfunction):
    if m.startswith("_"):
        continue
    try:
        sig = inspect.signature(fn)
    except Exception:  # noqa: BLE001
        sig = "?"
    print(f"  {m}{sig}")

print("=" * 20, "query signature")
print(inspect.signature(s.query))

print("=" * 20, "CanUseTool")
print(getattr(s, "CanUseTool", None))
print("=" * 20, "PermissionMode")
print(getattr(s, "PermissionMode", None))
print("=" * 20, "SettingSource")
print(getattr(s, "SettingSource", None))