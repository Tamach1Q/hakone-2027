"""`uv run hakone-app` / `python -m hakone_app`: launch the local dashboard."""
import sys
from pathlib import Path


def main() -> None:
    from streamlit.web import cli as stcli

    script = Path(__file__).with_name("dashboard.py")
    sys.argv = ["streamlit", "run", str(script), "--server.address", "localhost", "--browser.gatherUsageStats", "false", *sys.argv[1:]]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
