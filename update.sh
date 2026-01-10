#!/bin/bash

# This script automates updating the application from a Git repository
# and syncing Python dependencies. It is designed to be run on a
# deployment machine (e.g., a server or Raspberry Pi).

set -o errexit  # Exit immediately if a command exits with a non-zero status.
set -o nounset  # Treat unset variables as an error.
set -o pipefail # Return the exit status of the last command in the pipe that failed.

# --- Configuration ---
# Determine the project directory based on the script's location.
PROJECT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" &>/dev/null && pwd)
VENV_DIR="${PROJECT_DIR}/.venv"
LOG_FILE="${PROJECT_DIR}/logs/update.log"

# --- Functions ---

# Ensures the log directory and file exist.
setup_logging() {
  mkdir -p "$(dirname "$LOG_FILE")"
  touch "$LOG_FILE"
}

log() {
  # Appends a timestamped message to the log file and prints to stdout.
  echo "$(date '+%Y-%m-%d %H:%M:%S') - $1" | tee -a "$LOG_FILE"
}

update_repo() {
  log "Changing to project directory: ${PROJECT_DIR}"
  cd "$PROJECT_DIR"

  log "Pulling latest changes from Git..."
  if ! git pull origin main 2>&1 | tee -a "$LOG_FILE"; then
    log "ERROR: Git pull failed. Check log for details."
    return 1
  fi
  log "Git pull successful."
}

update_dependencies() {
  log "Updating dependencies using pip-sync..."
  if [ ! -f "${VENV_DIR}/bin/activate" ]; then
      log "WARNING: Virtual environment not found at ${VENV_DIR}. Skipping dependency update."
      return 0 # Not a fatal error, maybe venv is managed differently.
  fi

  source "${VENV_DIR}/bin/activate"
  # Use pip-sync to ensure the environment exactly matches requirements.txt
  if ! pip-sync 2>&1 | tee -a "$LOG_FILE"; then
      log "ERROR: pip-sync failed. The virtual environment may be out of sync. See output above."
      deactivate
      return 1
  fi
  deactivate
  log "Dependencies synced successfully."
}

# --- Main Script ---

setup_logging

log "=================================================="
log "Starting Application Update Script"

if ! update_repo || ! update_dependencies; then
  log "Update failed. Please check the log file for details."
  exit 1
fi

log "Application Update Script completed successfully."
log "=================================================="

exit 0