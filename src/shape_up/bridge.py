"""
Provides the bridge between the Python application and the Prolog solver engine.

This module handles executing Prolog, passing data, and parsing the results.
"""

import subprocess
import json
import sys
import os


class ShapeUpBridge:
    """
    Manages communication with a SWI-Prolog engine.

    This class formats Python data into Prolog facts, executes a specified Prolog
    script, and parses the JSON output and logs back into Python.
    """

    def __init__(self, engine_file):
        # 1. Resolve the absolute path to the Prolog engine file.
        # This handles both absolute paths and paths relative to the project root.
        if os.path.isabs(engine_file):
            self.engine_path = engine_file
        else:
            # Assume the path is relative to the project root.
            # The project root is two levels up from this script's directory.
            project_root = os.path.dirname(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            )
            self.engine_path = os.path.join(project_root, engine_file)

        if not os.path.exists(self.engine_path):
            print(
                f"❌ ERROR: Could not find Prolog file: {self.engine_path}",
                file=sys.stderr,
            )
            sys.exit(1)

        # Map basenames of files to their specific entry point predicates
        self.predicates = {
            "shapeup_pure.pl": "solve",
            "shapeup_caching.pl": "solve",
            "shapeup_failfirst.pl": "solve",
            "shapeup_expert.pl": "explain_solution",
        }
        self.main_predicate = self.predicates.get(
            os.path.basename(engine_file), "solve"
        )

    def _format_clues(self, rows, cols):
        """Converts Python dictionaries into Prolog assertz/1 commands."""
        facts = []
        for c in rows:
            facts.append(
                f"assertz(row_clue({c['index']}, {c['dir']}, {c['color']}, {c['shape']})),"
            )
        for c in cols:
            facts.append(
                f"assertz(col_clue({c['index']}, {c['dir']}, {c['color']}, {c['shape']})),"
            )
        return "".join(facts)

    def run(self, row_clues, col_clues, override_goal=None):
        """
        Injects data, runs the engine, tracks performance, and returns JSON.
        """
        # The main goal can be overridden for custom queries (like in the tutor).
        # If not, we construct a standard compound Prolog query:
        # 1. Start Timer.
        # 2. Run Solver.
        # 3. Stop Timer & Output JSON.
        default_goal = f"""
        statistics(cputime, T0),
        statistics(inferences, I0),
        
        (   {self.main_predicate}(Grid)
        ->  statistics(cputime, T1),
            statistics(inferences, I1),
            Time is T1 - T0,
            Inferences is I1 - I0,
            json_write_dict(current_output, json{{
                status: "success",
                grid: Grid,
                metrics: json{{
                    time_sec: Time,
                    inferences: Inferences
                }}
            }}),
            nl
        ;   json_write_dict(current_output, json{{status: "fail"}})
        ),
        halt.
        """

        prolog_goal = override_goal if override_goal is not None else default_goal
        prolog_query = f"""
        retractall(row_clue(_,_,_,_)),
        retractall(col_clue(_,_,_,_)),
        {self._format_clues(row_clues, col_clues)}
        {prolog_goal}
        """

        try:
            # Pass the entire query as a startup goal (-g) instead of via stdin.
            # This is more robust and prevents the process from exiting prematurely.
            command = [
                "swipl",
                "-q",
                "-g",
                "use_module(library(http/json))",
                "-s",
                self.engine_path,
                "-g",
                prolog_query,
            ]
            process_result = subprocess.run(
                command,
                text=True,
                capture_output=True,
                check=True,
            )

            # --- Robust Parsing Strategy ---
            # Prolog output might look like:
            # "Step 1... \n Step 2... \n { "status": "success" ... }"
            # We split the text from the JSON object.

            output_lines = process_result.stdout.split("\n")
            json_buffer = []
            logs = []
            json_started = False

            for line in output_lines:
                if not json_started and line.strip().startswith("{"):
                    json_started = True

                if json_started:
                    json_buffer.append(line)
                else:
                    if line.strip():  # Capture non-empty log lines
                        logs.append(line)

            json_str = "\n".join(json_buffer)

            if not json_str:
                return {
                    "status": "error",
                    "message": "No JSON output received",
                    "logs": logs,
                    "raw": process_result.stdout,
                }

            data = json.loads(json_str)
            data["logs"] = logs
            return data

        except subprocess.CalledProcessError as e:
            return {"status": "error", "message": e.stderr}
