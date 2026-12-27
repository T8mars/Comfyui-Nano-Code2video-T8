"""ComfyUI discovers only this V3 entry point. No Studio or web imports."""


async def comfy_entrypoint():
    from .nodes_t8 import NanoExtension

    return NanoExtension()


__all__ = ["comfy_entrypoint"]
