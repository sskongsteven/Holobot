"""Run directly as a Python script in IntelliJ for the full BASIC match demo."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from examples.demo_basic_match import main
if __name__ == '__main__':
    main()
