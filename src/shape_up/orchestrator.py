"""
Handles the orchestration of AI extraction and puzzle solving.
"""

import sys
import json
import csv
import logging
from pathlib import Path
from typing import Optional, Union, Dict, Any

from shape_up.vision import ImageClueExtractor

logger = logging.getLogger(__name__)


class PuzzleOrchestrator:
    """Orchestrates loading clues and running the solver."""

    def __init__(
        self,
        api_key: Optional[str],
        system_prompt_path: Union[str, Path],
        solve_prompt_path: Union[str, Path],
        log_dir: Union[str, Path],
        project_root: Path,
    ):
        self.project_root = project_root

        # Resolve paths to absolute for the extractor
        sys_prompt = Path(system_prompt_path)
        if not sys_prompt.is_absolute():
            sys_prompt = project_root / sys_prompt

        solve_prompt = Path(solve_prompt_path)
        if not solve_prompt.is_absolute():
            solve_prompt = project_root / solve_prompt

        log_d = Path(log_dir)
        if not log_d.is_absolute():
            log_d = project_root / log_d

        self.extractor = ImageClueExtractor(api_key, sys_prompt, solve_prompt, log_d)

    def load_from_json(self, filepath: Union[str, Path]) -> Dict[str, Any]:
        """Dev Mode: Loads clues directly from a local JSON file."""
        logger.info("📂 Loading clues from: %s", filepath)
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            logger.error("❌ Error loading JSON: %s", e)
            sys.exit(1)

    def extract_with_llm(self, image_path: str):
        """Prod Mode: Sends image to LLM and returns an AnalysisResult."""
        return self.extractor.extract(image_path)

    def solve_with_llm_from_clues(self, clues_data, puzzle_id=None):
        """Delegates solving from clues to the vision module."""
        return self.extractor.solve_from_clues(clues_data, puzzle_id=puzzle_id)

    def log_benchmark(self, record: Dict[str, Any]):
        """Appends a run record to the master benchmark CSV."""
        csv_path = self.project_root / "data" / "benchmark_results.csv"

        # Ensure parent directory exists
        csv_path.parent.mkdir(parents=True, exist_ok=True)

        file_exists = csv_path.exists()

        # Define standard columns for business analysis
        fieldnames = [
            "timestamp",
            "puzzle_id",
            "method",
            "status",
            "total_time_sec",
            "extract_time_sec",
            "solve_time_sec",
            "tokens_in",
            "tokens_out",
            "inferences",
            "accuracy",
            "vision_strict_acc",
            "vision_soft_acc",
            "vision_drift_count",
            "vision_hallucinations",
            "row_col_score",
            "cell_accuracy",
        ]

        try:
            with open(csv_path, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                if not file_exists:
                    writer.writeheader()
                writer.writerow({k: record.get(k, "") for k in fieldnames})
        except (IOError, OSError, csv.Error) as e:
            logger.error("❌ Failed to log benchmark: %s", e)
