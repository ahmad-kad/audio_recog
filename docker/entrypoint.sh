#!/usr/bin/env bash
# Source ROS, the built workspace, then the venv (python3 is the venv's), and run the command.
set -e
source /opt/ros/jazzy/setup.bash
source "$ROVER_VOICE_HOME/install/setup.bash"
source "$ROVER_VOICE_HOME/.venv/bin/activate"
export ROVER_DOA_CALIBRATION="${ROVER_DOA_CALIBRATION:-/calibration/.doa_calibration.json}"
exec "$@"
