"""Throwaway: shape của get_server_info()."""

import asyncio

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient


async def main() -> None:
    client = ClaudeSDKClient(options=ClaudeAgentOptions(setting_sources=["project"]))
    await client.connect()
    info = await client.get_server_info() or {}
    print("top keys:", list(info.keys()))
    commands = info.get("commands", [])
    print("n commands:", len(commands))
    print("first cmd keys:", list(commands[0].keys()) if commands else "-")
    print("output_style:", info.get("output_style"))
    print("builtin:", sum(1 for c in commands if c.get("builtin")))
    print("non-builtin:", [c["name"] for c in commands if not c.get("builtin")])
    await client.disconnect()


asyncio.run(main())