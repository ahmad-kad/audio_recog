# Voice node image: ROS 2 Jazzy on Ubuntu 24.04 (Python 3.12), arm64 or amd64.
# The rover's own stack (../repo, Dockerfile.rover) is Humble, so the voice node
# runs in this separate image and talks to it over ROS topics.
#
#   docker build -t rover-voice .
#   docker compose up            # see docker-compose.yml for the XIAO device
FROM ros:jazzy-ros-base

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models \
    ROVER_VOICE_HOME=/opt/rover_voice

RUN apt-get update && apt-get install -y --no-install-recommends \
      python3-venv python3-pip espeak-ng ffmpeg libportaudio2 \
      python3-colcon-common-extensions \
      ros-jazzy-diagnostic-msgs ros-jazzy-tf2-ros ros-jazzy-std-srvs \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/rover_voice
# Dependencies first, so editing code does not reinstall torch.
COPY requirements.txt pyproject.toml ./
RUN python3 -m venv --system-site-packages .venv \
 && .venv/bin/pip install -q -U pip \
 && .venv/bin/pip install -q -r requirements.txt

COPY src ./src
COPY ros ./ros
COPY scripts ./scripts
RUN .venv/bin/pip install -q --no-deps -e . \
 && . /opt/ros/jazzy/setup.sh && colcon build --base-paths ros \
 && rm -rf build log

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
VOLUME /models
ENTRYPOINT ["/entrypoint.sh"]
CMD ["ros2", "launch", "rover_voice_ros", "voice.launch.py"]
