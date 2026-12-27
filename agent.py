"""Start the local CLI / stdio MCP. No ComfyUI or GUI imports."""

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from nano_film.agent import main

    main()
