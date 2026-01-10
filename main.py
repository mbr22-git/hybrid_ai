"""
Main orchestrator for the Shape Up puzzle solver.
Features: Hybrid AI, Ground Truth Verification, and Token Auditing.
"""

import os
import argparse
import logging
import logging.config
import sys
from configparser import ConfigParser
from pathlib import Path
from dotenv import load_dotenv

# Ensure the src/shape_up directory is in PYTHONPATH
project_root = Path(__file__).resolve().parent
src_path = project_root / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

try:
    from shape_up.orchestrator import PuzzleOrchestrator
    from shape_up.workflows import run_ab_comparison, run_llm_only, run_hybrid_solve
except ModuleNotFoundError as e:
    print(
        "Error: A required module was not found. Make sure you are running from the project root "
    )
    print("and your PYTHONPATH is set up correctly.")
    print(f"Missing module: {e.name}")
    sys.exit(1)

# --- LOGGING SETUP ---
logging_conf_path = project_root / "logging.conf"
try:
    logging.config.fileConfig(logging_conf_path, disable_existing_loggers=False)
except Exception:  # pylint: disable=broad-exception-caught
    logging.basicConfig(level=logging.INFO, format="%(message)s")

logger = logging.getLogger(__name__)


def main():
    """Main entry point."""

    # Load environment variables from .env file
    load_dotenv()

    # --- Configuration Loading ---
    config = ConfigParser()
    config_path = project_root / "config.ini"
    config.read(config_path)

    # Load API Key
    # Priority: 1. Environment Variable (GEMINI_API_KEY) from .env or system
    #           2. config.ini [API] gemini_api_key
    api_key = os.environ.get("GEMINI_API_KEY") or config.get(
        "API", "gemini_api_key", fallback=None
    )

    # Load Settings
    default_json_path = config.get("Paths", "json_clues", fallback="data/clues.json")
    solutions_json_path = config.get(
        "Paths", "json_solutions", fallback="data/solutions.json"
    )
    prolog_engine = config.get(
        "Paths", "prolog_engine", fallback="src/shape_up/logic_engine.pl"
    )
    system_prompt_path = config.get(
        "Paths", "system_prompt", fallback="system_prompt.md"
    )
    solve_prompt_path = config.get(
        "Paths", "llm_solve_prompt", fallback="llm_solve_prompt.md"
    )
    log_dir = config.get("Paths", "log_dir", fallback="logs")

    # --- Argument Parsing ---
    parser = argparse.ArgumentParser(description="Shape Up Hybrid Solver")
    parser.add_argument("--image", help="Path to an image file (AI Mode)")
    parser.add_argument(
        "--verify", action="store_true", help="Compare AI output to clues.json"
    )
    parser.add_argument(
        "--compare", action="store_true", help="Run A/B comparison (Hybrid vs LLM Only)"
    )
    parser.add_argument(
        "--llm-only", action="store_true", help="Run only the LLM direct solver"
    )

    args = parser.parse_args()

    # Enforce the single configured engine
    args.engine = prolog_engine

    # Enforce API Key only if AI features are requested (Image Mode)
    if args.image and not api_key:
        print("\nCRITICAL ERROR: API Key missing for AI Mode.")
        print("----------------------------------------------------------------")
        print("To run the AI solver on an image, you need a Google Gemini API Key.")
        print("You have two options:")
        print("  1. Create a .env file in the project root containing:")
        print("     GEMINI_API_KEY=your_actual_api_key_here")
        print("  2. Or paste your key into config.ini under [API] gemini_api_key")
        print("----------------------------------------------------------------\n")
        sys.exit(1)

    orchestrator = PuzzleOrchestrator(
        api_key=api_key,
        system_prompt_path=system_prompt_path,
        solve_prompt_path=solve_prompt_path,
        log_dir=log_dir,
        project_root=project_root,
    )

    # Delegate to workflows
    if args.compare and args.image:
        run_ab_comparison(
            orchestrator,
            args.image,
            args.engine,
            default_json_path,
            solutions_json_path,
        )
    elif args.llm_only and args.image:
        run_llm_only(orchestrator, args.image, default_json_path, solutions_json_path)
    else:
        run_hybrid_solve(orchestrator, args, default_json_path)


if __name__ == "__main__":
    main()
