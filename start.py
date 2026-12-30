"""Portable desktop entry point."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == '__main__':
    try:
        if os.environ.get("NANOLIZE_BOOT") == "1" and Path(__file__).parent.name == "app":
            from studio.updates import apply_pending
            if apply_pending(Path(__file__).resolve().parents[1]):
                # No other app modules have been imported. Load the new package from disk.
                sys.modules.pop("studio.updates", None)
                sys.modules.pop("studio", None)
        from studio import startup_stage
        startup_stage("qt")
        if '--self-test' in sys.argv:
            os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu --autoplay-policy=no-user-gesture-required')
        from studio.main import main
        sys.exit(main())
    except Exception as exc:
        import traceback
        if sys.stderr:
            traceback.print_exc()
        if sys.platform=='win32' and '--self-test' not in sys.argv and os.environ.get("NANOLIZE_BOOT") != "1":
            import ctypes
            help_text = ("请在工作台虚拟环境安装 requirements-studio.txt 中的依赖。"
                         if Path(__file__).with_name("requirements-studio.txt").is_file()
                         else "请完整解压到可写目录，使用 Diagnose.cmd 检查。")
            ctypes.windll.user32.MessageBoxW(None,
                "启动失败。"+help_text+"\n"+str(exc)[:500],
                "Nano-Code2video Studio",16)
        sys.exit(1)
