#!/bin/bash

# This script automates the process of upgrading project dependencies.
# It follows the strategy outlined in docs/UPGRADING_DEPENDENCIES.md.
#
# --- Pre-flight Checks (Manual Steps) ---
# 1. Ensure you are on a new git branch (e.g., chore/dependency-upgrade).
# 2. Ensure all current work is committed.
# 3. Ensure your test suite passes before running this script.
# ------------------------------------------

set -o errexit  # Exit immediately if a command exits with a non-zero status.
set -o nounset  # Treat unset variables as an error.
set -o pipefail # Return the exit status of the last command in the pipe that failed.

# Determine the project directory based on the script's location and cd into it.
PROJECT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" &>/dev/null && pwd)
cd "$PROJECT_DIR"

echo "Starting project dependency upgrade process..."
echo "-----------------------------------------"

# Check if virtual environment exists
if [ ! -f ".venv/bin/activate" ]; then
    echo "Error: Virtual environment not found at './.venv/'"
    echo "Please ensure the virtual environment has been created in the project root."
    exit 1
fi

# 1. Activate Virtual Environment
echo "--> Activating virtual environment..."
source .venv/bin/activate

# 2. Upgrade core tools
echo "--> Upgrading pip and pip-tools..."
pip install --upgrade pip pip-tools

# 3. Re-compile requirements.txt with upgrades
echo "--> Compiling requirements.in to find the latest packages..."
pip-compile requirements.in --upgrade

# 4. Sync the virtual environment
echo "--> Syncing the virtual environment with the new requirements.txt..."
pip-sync

deactivate

echo ""
echo "✅ Dependency upgrade complete!"
echo ""
echo "IMPORTANT: Please thoroughly test the application now."
echo "Run the automated test suite (pytest) and perform manual testing."
echo "Once satisfied, commit the updated 'requirements.in' and 'requirements.txt' files."