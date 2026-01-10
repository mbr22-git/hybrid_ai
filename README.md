# Shape Up: Neuro-Symbolic Hybrid AI Solver

> **"Precision, not just probability."**

A robust solver for "Shape Up" logic puzzles that demonstrates the power of **Neuro-Symbolic AI** for enterprise reliability.

---

## 🌐 The "Hybrid AI" Series (LinkedIn)

This repository serves as the technical proof-of-concept for my 4-part LinkedIn series on **Making AI Enterprise Ready**.

I built this project to test a theory: **That we can solve the "reliability gap" in Generative AI by tethering it to deterministic logic.**

For critical business systems to be enterprise-grade, they should be **auditable, repeatable, and explainable**. My career has taught me that trust isn't built when the roadmap goes to plan; it’s built when navigating through the roadblocks. This project documents that journey—from "AI that guesses" to "AI that knows."

### 📚 Read the Series:

* **Day 1: The Idea** — [The Trust Gap: Why "Chatbot" AI isn't ready for the Boardroom](https://lnkd.in/ep4waQee)
    * *The Spark:* When my children gifted me a puzzle book for Christmas, I turned to the "Shape Up" page and saw the ideal vehicle for my curiosity. I dug out my university copy of *Bratko’s Prolog Programming for Artificial Intelligence* to demonstrate the Neuro-Symbolic architecture currently being championed by DeepMind and WolframAlpha.

* **Day 2: The Build** — [Constraints are Strategy: Fixing "Index Drift"](https://lnkd.in/eJP7m57Z)
    * *The Roadblock:* I encountered "Index Drift"—a failure mode where the AI ignored empty rows. As I noted, "Trust isn't built when the roadmap goes to plan." I solved this by implementing a "Dense Scan" governance layer, proving that constraints are a strategy, not a limitation.

* **Day 3: The Demo** — [The A/B Comparison: 1,000x Speedup](https://lnkd.in/eJJvr9QC)
    * *The Proof:* A head-to-head comparison demonstrating the sheer efficiency of Hybrid AI.

* **Day 4: The Conclusion** — [The Future of Enterprise AI](https://www.linkedin.com/posts/mayadrassam_aistrategy-neurosymbolic-deepmind-activity-7411670079731453952-l55z?utm_source=share&utm_medium=member_desktop&rcm=ACoAABKKnBoB7bUGNWTWP0uSkRhA10MMUFNc7mM)
    * *The Vision:* Scaling LLMs *ad infinitum* doesn’t seem like the answer. By combining the **probabilistic creativity** of LLMs with the **grounded truth** of Logic, we get the best of both worlds.

---

## 📖 Project Overview

Large Language Models (LLMs) like ChatGPT and Gemini are powerful, but their power is also their **Achilles' heel**: they are fundamentally probabilistic. They are giant statistical machines that learn correlations, not logic.

This project implements a **Neuro-Symbolic (Hybrid)** architecture to solve this:

1.  **LLM Agent ("The Neuro"):** Uses Google Gemini for the probabilistic creativity required to read the messy, real-world context of an image.
2.  **Symbolic Agent ("The Logic"):** Uses SWI-Prolog for grounded reasoning. It doesn't guess, and it never hallucinates.
3.  **Coordination Layer:** The engineering "trick" that binds them together.

### The Results (Head-to-Head Benchmark)

I ran a comparison between a pure end-to-end GenAI solver and this Hybrid system.

| Metric       | Pure GenAI (LLM Only) | Hybrid AI (Neuro-Symbolic) | Improvement        |
| :----------- | :-------------------- | :------------------------- | :----------------- |
| **Accuracy** | ~30% (Complex Grids)  | **100%**                   | **Reliability**    |
| **Time**     | ~275 Seconds          | **0.26 Seconds**           | **1,000x Speedup** |
| **Tokens**   | ~29,000               | ~1,600                     | **95% Reduction**  |
| **Cost**     | ~£4.50 (est. burn)    | **£0.69**                  | **650% Savings**   |

---

## 🚀 Features

* **Hybrid Architecture**: Uses LLM for Vision (Perception), Prolog for Logic (Reasoning).
* **"Dense Scan" Governance**: Enforces a rigid JSON schema to prevent "Index Drift" (treating empty space as null data).
* **Ground Truth Verification**: Validates AI extraction against known data to prevent "Garbage In, Garbage Out".
* **A/B Benchmarking**: Compare the Hybrid approach against a pure "LLM-only" approach to see the difference in reasoning capabilities.
* **Detailed Metrics**: Tracks token usage, latency, and Prolog inferences.

## 🛠️ Prerequisites

1.  **Python 3.10+**
2.  **SWI-Prolog**: Must be installed and available in your system PATH as `swipl`.
    * *Mac*: `brew install swi-prolog`
    * *Linux*: `sudo apt-get install swi-prolog`
    * *Windows*: Download from swi-prolog.org
3.  **Google Gemini API Key**: Required for image processing.

## 📦 Installation

1.  **Clone the repository**:
    ```bash
    git clone <repo_url>
    cd shape_up_public
    ```

2.  **Install Python dependencies**:
    ```bash
    python -m venv .venv
    source .venv/bin/activate  # or .venv\Scripts\activate on Windows
    pip install -r requirements.txt
    ```

3.  **Configure API Key**:
    Create a `.env` file in the project root:
    ```bash
    GEMINI_API_KEY=your_api_key_here
    ```
    *(Alternatively, you can add it to `config.ini`, but `.env` is more secure).*

## 🏃‍♂️ Usage Workflows

### 1. Hybrid Solve (Image -> Prolog)
The standard workflow. The AI looks at the image, extracts the clues using the "Dense Scan" method, and sends them to Prolog to solve.

```bash
python main.py --image path/to/puzzle.jpg
```

### 2. Verified Hybrid Solve
If you have the ground truth for a puzzle in `data/clues.json`, you can run with verification. This ensures the LLM extracted the clues correctly before attempting to solve.

```bash
python main.py --image path/to/puzzle.jpg --verify
```

### 3. Offline Mode (File -> Prolog)
Run the solver on existing JSON data without using the API. Useful for testing the Prolog logic engine.

```bash
python main.py
```

### 4. A/B Comparison (Hybrid vs. LLM-Only)
Run a benchmark to compare the Hybrid approach against asking the LLM to solve the grid directly.

```bash
python main.py --image path/to/puzzle.jpg --compare
```

## 📂 Project Structure

*   `src/shape_up/`: Python source code (Orchestrator, Vision, Bridge).
*   `src/shape_up/logic_engine.pl`: The Prolog solver engine.
*   `data/`: Contains puzzle images and JSON ground truth files.
*   `config.ini`: Configuration for paths and defaults.
*   `main.py`: Entry point for the application.
*   `system_prompt.md` / `llm_solve_prompt.md`: System prompts for the Hybrid and LLM-only solvers.
*   `update.sh` / `upgrade_dependencies.sh`: Scripts to sync with Git and upgrade Python packages.
