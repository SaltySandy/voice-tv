from launcher.browser import launch_stream
from launcher.fox_world_cup import open_world_cup_coverage
from launcher.italy_route import ensure_italy_route
from launcher.rai_stream import open_rai_channel
from launcher.window_manager import prepare_new_stream


def launch_channel(config: dict, channel: dict) -> str:
    prepare_new_stream()
    name = channel.get("name", "Channel")

    if name == "World Cup":
        return open_world_cup_coverage(config)

    if channel.get("use_playwright") or "raiplay.it" in channel.get("url", ""):
        return open_rai_channel(config, channel)

    if channel.get("requires_italy_route"):
        ensure_italy_route(config)

    launch_stream(channel["url"], config.get("browser", "auto"), label=name)
    return name
