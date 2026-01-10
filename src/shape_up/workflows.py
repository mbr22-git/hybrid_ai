"""
Defines the high-level workflows available in the application.
"""

import sys
import json
import time
import datetime
import re
import logging
from pathlib import Path

from shape_up.bridge import ShapeUpBridge
from shape_up.display import Visualizer
from shape_up.analytics import (
    Verifier,
    GroundTruthLoader,
    VisionScorer,
    GridScorer,
)
from shape_up.models import AnalysisStatus

logger = logging.getLogger(__name__)


def run_ab_comparison(
    orchestrator, image_path, engine_path, default_json_path, solutions_json_path
):
    """Runs the A/B comparison workflow (Hybrid vs LLM Only)."""
    logger.info("⚔️  Starting A/B Comparison: Hybrid vs LLM Only")

    puzzle_id = GroundTruthLoader.get_id_from_filename(image_path)
    gt_loader = GroundTruthLoader(default_json_path, solutions_json_path)
    ground_truth = gt_loader.load(puzzle_id)

    if not ground_truth:
        logger.warning(
            "⚠️  Ground Truth not found for %s. Comparison will be limited.", puzzle_id
        )

    # --- PHASE 1: VISION TEST (Extraction & Scoring) ---
    logger.info("\n🔹 Phase 1: Vision Test (Extraction)...")
    extract_result = orchestrator.extract_with_llm(image_path)

    if extract_result.status != AnalysisStatus.SUCCESS or not extract_result.data:
        logger.error(
            "❌ Vision extraction failed: %s", extract_result.error or "No data"
        )
        if not ground_truth:
            return

    # Score Vision
    vision_metrics = None
    if ground_truth and extract_result.data:
        vision_metrics = VisionScorer.score(extract_result.data, ground_truth.clues)
        logger.info(
            "   👁️  Vision Accuracy: Strict=%.1f%%, Soft=%.1f%%, Drift=%d",
            vision_metrics.strict_accuracy * 100,
            vision_metrics.soft_accuracy * 100,
            vision_metrics.drift_count,
        )

    # Log Vision Run (We log this as a separate 'vision' method entry or part of the others)
    # For A/B, we will log it attached to the solver runs to keep rows aligned.

    # --- PHASE 2: REASONING TEST (LLM with Ground Truth) ---
    logger.info("\n🔹 Phase 2: Reasoning Test (LLM with Ground Truth)...")

    # Use Ground Truth clues if available, otherwise fall back to extracted
    clues_source = (
        ground_truth.clues
        if ground_truth
        else extract_result.data.get("llm_extracted_puzzle", {})
    )

    llm_solve_result = orchestrator.solve_with_llm_from_clues(
        clues_source, puzzle_id=puzzle_id
    )

    if llm_solve_result:
        resp = llm_solve_result["response"]
        usage = resp.usage_metadata
        solve_duration = llm_solve_result["duration"]

        # Parse Grid
        llm_grid = None
        try:
            text = resp.text
            if text.strip().startswith("```"):
                text = re.sub(r"^```(json)?\s*", "", text.strip())
                text = re.sub(r"\s*```$", "", text)
            llm_json = json.loads(text)
            llm_grid = llm_json.get("grid")
        except (json.JSONDecodeError, ValueError, TypeError):
            pass

        # Score Grid
        reasoning_metrics = None
        if ground_truth and ground_truth.solution_grid:
            reasoning_metrics = GridScorer.score(llm_grid, ground_truth.solution_grid)
            logger.info(
                "   🧠 LLM Reasoning: Score=%d/12, Cells=%.1f%%",
                reasoning_metrics.row_col_score,
                reasoning_metrics.cell_accuracy * 100,
            )

        # Calculate tokens based on TOTAL to capture hidden thinking tokens
        extract_total = (
            extract_result.metrics.get("total_tokens", 0)
            if extract_result.metrics
            else 0
        )
        extract_prompt = (
            extract_result.metrics.get("prompt_tokens", 0)
            if extract_result.metrics
            else 0
        )

        solve_total = usage.total_token_count if usage else 0
        solve_prompt = usage.prompt_token_count if usage else 0

        total_tokens = extract_total + solve_total
        total_prompt = extract_prompt + solve_prompt
        # Derived response tokens (includes thinking)
        total_response = total_tokens - total_prompt

        # Log LLM Benchmark
        orchestrator.log_benchmark(
            {
                "timestamp": datetime.datetime.now().isoformat(),
                "puzzle_id": puzzle_id,
                "method": "llm_only_gt" if ground_truth else "llm_only_raw",
                "status": "completed" if llm_grid else "failed",
                "total_time_sec": (
                    extract_result.metrics.get("duration_sec", 0)
                    if extract_result.metrics
                    else 0
                )
                + solve_duration,
                "extract_time_sec": (
                    extract_result.metrics.get("duration_sec", 0)
                    if extract_result.metrics
                    else 0
                ),
                "solve_time_sec": solve_duration,
                "tokens_in": total_prompt,
                "tokens_out": total_response,
                "inferences": 0,
                "accuracy": (
                    f"{reasoning_metrics.cell_accuracy*100:.0f}%"
                    if reasoning_metrics
                    else "N/A"
                ),
                # Granular Metrics
                "vision_strict_acc": (
                    f"{vision_metrics.strict_accuracy:.2f}" if vision_metrics else ""
                ),
                "vision_soft_acc": (
                    f"{vision_metrics.soft_accuracy:.2f}" if vision_metrics else ""
                ),
                "vision_drift_count": (
                    vision_metrics.drift_count if vision_metrics else ""
                ),
                "vision_hallucinations": (
                    vision_metrics.hallucinations if vision_metrics else ""
                ),
                "row_col_score": (
                    reasoning_metrics.row_col_score if reasoning_metrics else ""
                ),
                "cell_accuracy": (
                    f"{reasoning_metrics.cell_accuracy:.2f}"
                    if reasoning_metrics
                    else ""
                ),
            }
        )
    else:
        logger.error("❌ LLM Solver failed to return a response.")
        orchestrator.log_benchmark(
            {
                "timestamp": datetime.datetime.now().isoformat(),
                "puzzle_id": puzzle_id,
                "method": "llm_only_gt" if ground_truth else "llm_only_raw",
                "status": "failed",
                "total_time_sec": (
                    extract_result.metrics.get("duration_sec", 0)
                    if extract_result.metrics
                    else 0
                ),
                "extract_time_sec": (
                    extract_result.metrics.get("duration_sec", 0)
                    if extract_result.metrics
                    else 0
                ),
                "solve_time_sec": 0,
                "accuracy": "0%",
            }
        )

    # --- PHASE 3: REASONING TEST (Prolog with Ground Truth) ---
    logger.info("\n🔹 Phase 3: Reasoning Test (Prolog with Ground Truth)...")

    bridge = ShapeUpBridge(engine_path)
    prolog_start = time.time()

    # Ensure we pass the correct structure to Prolog
    # clues_source is a dict with 'rows' and 'cols'
    prolog_result = bridge.run(
        clues_source.get("rows", []), clues_source.get("cols", [])
    )
    prolog_duration = time.time() - prolog_start

    # Score Prolog Grid
    prolog_metrics = None
    if ground_truth and ground_truth.solution_grid:
        prolog_metrics = GridScorer.score(
            prolog_result.get("grid"), ground_truth.solution_grid
        )
        logger.info(
            "   🧠 Prolog Reasoning: Score=%d/12, Cells=%.1f%%",
            prolog_metrics.row_col_score,
            prolog_metrics.cell_accuracy * 100,
        )

    orchestrator.log_benchmark(
        {
            "timestamp": datetime.datetime.now().isoformat(),
            "puzzle_id": puzzle_id,
            "method": "hybrid_gt" if ground_truth else "hybrid_raw",
            "status": prolog_result["status"],
            "total_time_sec": (
                extract_result.metrics.get("duration_sec", 0)
                if extract_result.metrics
                else 0
            )
            + prolog_duration,
            "extract_time_sec": (
                extract_result.metrics.get("duration_sec", 0)
                if extract_result.metrics
                else 0
            ),
            "solve_time_sec": prolog_duration,
            "tokens_in": (
                extract_result.metrics.get("prompt_tokens", 0)
                if extract_result.metrics
                else 0
            ),
            "tokens_out": (
                extract_result.metrics.get("response_tokens", 0)
                if extract_result.metrics
                else 0
            ),
            "inferences": prolog_result.get("metrics", {}).get("inferences", 0),
            "accuracy": (
                f"{prolog_metrics.cell_accuracy*100:.0f}%" if prolog_metrics else "N/A"
            ),
            # Granular Metrics
            "vision_strict_acc": (
                f"{vision_metrics.strict_accuracy:.2f}" if vision_metrics else ""
            ),
            "vision_soft_acc": (
                f"{vision_metrics.soft_accuracy:.2f}" if vision_metrics else ""
            ),
            "vision_drift_count": vision_metrics.drift_count if vision_metrics else "",
            "vision_hallucinations": (
                vision_metrics.hallucinations if vision_metrics else ""
            ),
            "row_col_score": prolog_metrics.row_col_score if prolog_metrics else "",
            "cell_accuracy": (
                f"{prolog_metrics.cell_accuracy:.2f}" if prolog_metrics else ""
            ),
        }
    )

    # --- SAVE & REPORT ---
    out_file = Path("logs") / "ab_comparison_results.json"
    out_file.parent.mkdir(exist_ok=True)

    # Simplified summary for the JSON file
    comparison_results = {
        "puzzle_id": puzzle_id,
        "vision": vision_metrics.__dict__ if vision_metrics else {},
        "llm_reasoning": reasoning_metrics.__dict__ if reasoning_metrics else {},
        "prolog_reasoning": prolog_metrics.__dict__ if prolog_metrics else {},
    }

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(comparison_results, f, indent=2, default=str)

    print("\n📊 A/B COMPARISON SUMMARY")
    print(f"   ID: {puzzle_id}")
    if vision_metrics:
        print(
            f"   Vision: {vision_metrics.strict_accuracy*100:.1f}% Strict, {vision_metrics.drift_count} Drifts"
        )
    if reasoning_metrics:
        print(f"   LLM Reasoning: {reasoning_metrics.row_col_score}/12")
    if prolog_metrics:
        print(f"   Prolog Reasoning: {prolog_metrics.row_col_score}/12")
    sys.exit(0)


def run_llm_only(orchestrator, image_path, default_json_path, solutions_json_path):
    """
    Runs the LLM-only workflow with Ground Truth injection.
    1. Extracts clues (Vision Test).
    2. Solves using Ground Truth clues if available (Reasoning Test).
    """
    logger.info("🔹 Running LLM Only Approach (Reasoning Benchmark)...")

    puzzle_id = GroundTruthLoader.get_id_from_filename(image_path)
    gt_loader = GroundTruthLoader(default_json_path, solutions_json_path)
    ground_truth = gt_loader.load(puzzle_id)

    # 1. Extract (Vision)
    extract_result = orchestrator.extract_with_llm(image_path)

    vision_metrics = None
    if extract_result.status == AnalysisStatus.SUCCESS and ground_truth:
        vision_metrics = VisionScorer.score(extract_result.data, ground_truth.clues)
        logger.info(
            "   👁️  Vision Accuracy: Strict=%.1f%%, Drift=%d",
            vision_metrics.strict_accuracy * 100,
            vision_metrics.drift_count,
        )

    # 2. Solve (Reasoning)
    # Use GT clues if available to isolate reasoning capability
    # Safety check: If no GT and extraction failed, we can't proceed.
    if not ground_truth and (
        extract_result.status != AnalysisStatus.SUCCESS or not extract_result.data
    ):
        logger.error("❌ Cannot solve: No Ground Truth and extraction failed.")
        return

    clues_source = (
        ground_truth.clues
        if ground_truth
        else extract_result.data.get("llm_extracted_puzzle", {})
    )

    solve_result = orchestrator.solve_with_llm_from_clues(
        clues_source, puzzle_id=puzzle_id
    )

    if solve_result:
        resp = solve_result["response"]
        usage = resp.usage_metadata
        duration = solve_result["duration"]

        # Parse & Score
        llm_grid = None
        try:
            text = resp.text
            if text.strip().startswith("```"):
                text = re.sub(r"^```(json)?\s*", "", text.strip())
                text = re.sub(r"\s*```$", "", text)
            llm_json = json.loads(text)
            llm_grid = llm_json.get("grid")
        except (json.JSONDecodeError, ValueError, TypeError):
            pass

        reasoning_metrics = None
        if ground_truth and ground_truth.solution_grid:
            reasoning_metrics = GridScorer.score(llm_grid, ground_truth.solution_grid)
            logger.info("   🧠 Reasoning Score: %d/12", reasoning_metrics.row_col_score)

        # Calculate tokens based on TOTAL to capture hidden thinking tokens
        extract_total = (
            extract_result.metrics.get("total_tokens", 0)
            if extract_result.metrics
            else 0
        )
        extract_prompt = (
            extract_result.metrics.get("prompt_tokens", 0)
            if extract_result.metrics
            else 0
        )

        solve_total = usage.total_token_count if usage else 0
        solve_prompt = usage.prompt_token_count if usage else 0

        total_tokens = extract_total + solve_total
        total_prompt = extract_prompt + solve_prompt
        # Derived response tokens (includes thinking)
        total_response = total_tokens - total_prompt

        # Log LLM Run to CSV
        orchestrator.log_benchmark(
            {
                "timestamp": datetime.datetime.now().isoformat(),
                "puzzle_id": puzzle_id,
                "method": "llm_only_gt" if ground_truth else "llm_only_raw",
                "status": "completed" if llm_grid else "failed",
                "total_time_sec": (
                    extract_result.metrics.get("duration_sec", 0)
                    if extract_result.metrics
                    else 0
                )
                + duration,
                "extract_time_sec": (
                    extract_result.metrics.get("duration_sec", 0)
                    if extract_result.metrics
                    else 0
                ),
                "solve_time_sec": duration,
                "tokens_in": total_prompt,
                "tokens_out": total_response,
                "inferences": 0,
                "accuracy": (
                    f"{reasoning_metrics.cell_accuracy*100:.0f}%"
                    if reasoning_metrics
                    else "N/A"
                ),
                # Granular
                "vision_strict_acc": (
                    f"{vision_metrics.strict_accuracy:.2f}" if vision_metrics else ""
                ),
                "vision_soft_acc": (
                    f"{vision_metrics.soft_accuracy:.2f}" if vision_metrics else ""
                ),
                "vision_drift_count": (
                    vision_metrics.drift_count if vision_metrics else ""
                ),
                "vision_hallucinations": (
                    vision_metrics.hallucinations if vision_metrics else ""
                ),
                "row_col_score": (
                    reasoning_metrics.row_col_score if reasoning_metrics else ""
                ),
                "cell_accuracy": (
                    f"{reasoning_metrics.cell_accuracy:.2f}"
                    if reasoning_metrics
                    else ""
                ),
            }
        )

        print("\n🧩 LLM SOLUTION:")
        print(resp.text)
    else:
        logger.error("❌ LLM Only failed.")
        sys.exit(1)


def run_hybrid_solve(orchestrator, args, default_json_path):
    """Runs the standard Hybrid workflow (Image or File -> Prolog)."""
    puzzle_data = None
    ai_stats = None

    if args.image:
        # AI MODE
        result = orchestrator.extract_with_llm(args.image)

        if result.status == AnalysisStatus.SUCCESS:
            if result.data is None or result.metrics is None:
                logger.error("❌ Analysis succeeded but returned incomplete data.")
                sys.exit(1)

            # Use the filename (without extension) as the puzzle ID (e.g., "puzzle_47")
            puzzle_name = Path(args.image).stem.lower()
            raw_data = result.data.get("llm_extracted_puzzle", result.data)
            puzzle_data = {puzzle_name: raw_data}
            ai_stats = result.metrics

            print("\n📊 AI PERFORMANCE METRICS")
            print(f"   ⏱️  Latency:      {ai_stats['duration_sec']:.2f}s")
            print(f"   🪙  Tokens In:    {ai_stats['prompt_tokens']}")
            print(f"   🪙  Tokens Out:   {ai_stats['response_tokens']}")
            print(f"   💰  Total Tokens: {ai_stats['total_tokens']}")
            print("-" * 30)

            if args.verify:
                # Pass raw_data so Verifier sees the rows/cols directly
                if not Verifier.verify_accuracy(
                    raw_data, default_json_path, puzzle_id=puzzle_name
                ):
                    logger.error("❌ Verification failed. Aborting solver.")
                    sys.exit(1)
        else:
            logger.error("❌ Extraction failed: %s", result.error)
            sys.exit(1)

    else:
        # FILE MODE (Default)
        puzzle_data = orchestrator.load_from_json(default_json_path)
        logger.info("📂 Loaded %d puzzles from local file.", len(puzzle_data))

    # 2. SOLVE (Bridge)
    if puzzle_data:
        logger.info("\n🚀 Connecting to Prolog Engine: %s...", args.engine)
        bridge = ShapeUpBridge(args.engine)

        all_solutions = {}

        for puzzle_name, active_puzzle in puzzle_data.items():
            logger.info("\n🧩 Processing: %s", puzzle_name)

            # Print extracted clues for manual verification
            logger.info("📋 EXTRACTED CLUES:")
            for side in ["rows", "cols"]:
                for item in active_puzzle.get(side, []):
                    logger.info(
                        "   %s %s: %s %s pointing %s",
                        side[:-1].upper(),
                        item["index"],
                        item["color"],
                        item["shape"],
                        item["dir"],
                    )

            result = bridge.run(
                active_puzzle.get("rows", []), active_puzzle.get("cols", [])
            )

            all_solutions[puzzle_name] = result

            # 3. REPORT
            if result["status"] == "success":
                if result.get("logs"):
                    logger.info("\n%s", "=" * 40)
                    logger.info(" 🧠 EXPERT REASONING LOG")
                    logger.info("%s", "=" * 40)
                    for log in result["logs"]:
                        if log.strip():
                            logger.info(log)

                Visualizer.display(result["grid"])

                metrics = result.get("metrics", {})
                logger.info("\n📊 SOLVER METRICS")
                logger.info("   Time:       %.4fs", metrics.get("time_sec", 0))
                logger.info(
                    "   Inferences: %s", format(metrics.get("inferences", 0), ",")
                )

                # Log Successful Hybrid Run to CSV (Crucial for Phase 2)
                orchestrator.log_benchmark(
                    {
                        "timestamp": datetime.datetime.now().isoformat(),
                        "puzzle_id": puzzle_name,
                        "method": "hybrid",
                        "status": "success",
                        "total_time_sec": (ai_stats["duration_sec"] if ai_stats else 0)
                        + metrics.get("time_sec", 0),
                        "extract_time_sec": ai_stats["duration_sec"] if ai_stats else 0,
                        "solve_time_sec": metrics.get("time_sec", 0),
                        "tokens_in": ai_stats["prompt_tokens"] if ai_stats else 0,
                        "tokens_out": ai_stats["response_tokens"] if ai_stats else 0,
                        "inferences": metrics.get("inferences", 0),
                        "accuracy": "100%",
                    }
                )

            else:
                logger.error("❌ Prolog Failed.")
                if result.get("raw"):
                    logger.error("Raw Output: %s", result["raw"])

                # Log Failed Hybrid Run
                metrics = result.get("metrics", {})
                orchestrator.log_benchmark(
                    {
                        "timestamp": datetime.datetime.now().isoformat(),
                        "puzzle_id": puzzle_name,
                        "method": "hybrid",
                        "status": "failed",
                        "total_time_sec": (ai_stats["duration_sec"] if ai_stats else 0)
                        + metrics.get("time_sec", 0),
                        "extract_time_sec": ai_stats["duration_sec"] if ai_stats else 0,
                        "solve_time_sec": metrics.get("time_sec", 0),
                        "tokens_in": ai_stats["prompt_tokens"] if ai_stats else 0,
                        "tokens_out": ai_stats["response_tokens"] if ai_stats else 0,
                        "inferences": metrics.get("inferences", 0),
                        "accuracy": "0%",
                    }
                )

            logger.info("-" * 30)

        # --- MERGE & SAVE LOGIC ---
        # Only save clues and solutions if Prolog found a valid solution.
        # We merge with existing files to avoid overwriting other puzzles.

        clues_path = Path(default_json_path)
        solutions_path = Path("data/solutions.json")
        if not solutions_path.is_absolute():
            # Assuming project_root is available in context or we use relative
            # Here we use relative to CWD as per original logic, or pass project_root
            # But since this is a function, we'll assume CWD is project root for now
            # or better, use the orchestrator's project_root if available.
            # However, orchestrator is passed in.
            solutions_path = orchestrator.project_root / "data" / "solutions.json"

        # 1. Load existing data
        existing_clues = {}
        if clues_path.exists():
            try:
                with open(clues_path, "r", encoding="utf-8") as f:
                    existing_clues = json.load(f)
            except (IOError, OSError, json.JSONDecodeError):
                logger.warning("⚠️  Could not read existing clues file.")

        existing_solutions = {}
        if solutions_path.exists():
            try:
                with open(solutions_path, "r", encoding="utf-8") as f:
                    existing_solutions = json.load(f)
            except (IOError, OSError, json.JSONDecodeError):
                logger.warning("⚠️  Could not read existing solutions file.")

        # 2. Update with successful runs only
        solutions_updated = False
        clues_updated = False

        for p_name, res in all_solutions.items():
            if res["status"] == "success":
                existing_solutions[p_name] = res
                if p_name in puzzle_data:
                    existing_clues[p_name] = puzzle_data[p_name]
                    clues_updated = True
                solutions_updated = True
                logger.info("✅ Verified solution for '%s'. Staging for save.", p_name)
            elif args.image and p_name in puzzle_data:
                # Prolog failed, but we have new clues. Ask user.
                print(f"\n⚠️  Prolog failed to solve '{p_name}'.")
                try:
                    choice = (
                        input(
                            f"   Do you want to save the extracted clues for '{p_name}' anyway? [y/N] "
                        )
                        .strip()
                        .lower()
                    )
                except EOFError:
                    choice = "n"

                if choice == "y":
                    existing_clues[p_name] = puzzle_data[p_name]
                    clues_updated = True
                    logger.info(
                        "💾 Staging extracted clues for '%s' (User Override).", p_name
                    )

        # 3. Write back to disk
        if clues_updated and args.image:
            try:
                with open(clues_path, "w", encoding="utf-8") as f:
                    json.dump(existing_clues, f, indent=2)
                logger.info("💾 Updated clues in: %s", clues_path)
            except (IOError, OSError) as e:
                logger.error("❌ Failed to save clues: %s", e)

        if solutions_updated:
            try:
                solutions_path.parent.mkdir(parents=True, exist_ok=True)
                with open(solutions_path, "w", encoding="utf-8") as f:
                    json.dump(existing_solutions, f, indent=2)
                logger.info("💾 Updated solutions in: %s", solutions_path)
            except (IOError, OSError) as e:
                logger.error("❌ Failed to save solutions: %s", e)

        if not clues_updated and not solutions_updated:
            logger.info("ℹ️  No changes saved.")

    else:
        logger.error("❌ No puzzle data loaded.")
