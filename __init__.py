"""ComfyUI V3 entry point and browser upload controls. No Studio dependency."""

WEB_DIRECTORY = "./web"


async def comfy_entrypoint():
    from .nodes_t8 import NanoExtension

    return NanoExtension()


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
