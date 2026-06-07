import sys
import os

os.chdir(r"C:\z-isxod")
sys.path.insert(0, r"C:\z-isxod")

# Unbuffer all output
sys.stdout.reconfigure(line_buffering=True)
sys.stderr.reconfigure(line_buffering=True)

print("Starting bot...", flush=True)

try:
    from bot import main
    import asyncio
    asyncio.run(main())
except Exception as e:
    import traceback
    print(f"BOT CRASHED: {e}", flush=True)
    traceback.print_exc()
    sys.exit(1)
