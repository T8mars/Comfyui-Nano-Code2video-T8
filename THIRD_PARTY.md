# External components

The source repository and the Comfy Registry package contain no model weights or third-party executables. Install only the components needed for your workflow. Each remains subject to its upstream terms.

| Component | Use | Reference build |
| --- | --- | --- |
| [Blender](https://www.blender.org/about/license/) | Scene construction, rendering and control passes in a separate process | [4.5 LTS](https://download.blender.org/release/Blender4.5/) |
| [FFmpeg and ffprobe](https://ffmpeg.org/legal.html) | Audio analysis, clip decoding and video export | [FFmpeg](https://ffmpeg.org/download.html) |
| [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/b13721/LICENSE) | Optional local shot planning | [b13721](https://github.com/ggml-org/llama.cpp/releases/tag/b13721) |
| [Qwen3-1.7B GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) | Optional text model, unmodified Q8_0 weights under Apache 2.0 | [Mirror and license](https://huggingface.co/t8star/Nano-Code2video-Comfy/tree/main) |
| [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html) | Studio desktop interface only | [PySide6 6.9.3](https://pypi.org/project/PySide6/6.9.3/) |

The ComfyUI extension uses the host's PyTorch, NumPy and Pillow packages. Studio uses a separate Python environment with NumPy and Pillow.
