# Whisper on the Jetson GPU: CTranslate2 built with CUDA for the Orin (sm_87), on top of
# the rover's own JetPack image (CUDA 12.6, cuDNN, Python 3.10), so no new base is pulled.
#   docker build -t whisper-gpu -f gpu/Dockerfile .
#   docker run -d --name whisper-gpu --runtime nvidia --network host -v voice-models:/models \
#       -e HF_HOME=/models -e HF_HUB_OFFLINE=1 -e WHISPER_MODEL=base.en whisper-gpu
FROM intel-sys-rover:latest

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 CT2_VERSION=v4.5.0

RUN apt-get update && apt-get install -y --no-install-recommends \
      git cmake build-essential libopenblas-dev python3-dev python3-pip \
 && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 --branch ${CT2_VERSION} --recursive --shallow-submodules \
      https://github.com/OpenNMT/CTranslate2.git /opt/ct2

RUN cd /opt/ct2 && mkdir build && cd build \
 && cmake .. -DCMAKE_BUILD_TYPE=Release -DWITH_CUDA=ON -DWITH_CUDNN=ON \
      -DWITH_MKL=OFF -DWITH_OPENBLAS=ON -DOPENMP_RUNTIME=COMP \
      -DCUDA_ARCH_LIST="8.7" -DCUDA_NVCC_FLAGS="-Xfatbin=-compress-all" \
 && make -j$(nproc) && make install && ldconfig

RUN pip3 install -r /opt/ct2/python/install_requirements.txt \
 && cd /opt/ct2/python && python3 setup.py bdist_wheel \
 && pip3 install dist/*.whl \
 && pip3 install "faster-whisper==1.2.1" \
 && rm -rf /opt/ct2/build

COPY gpu/whisper_server.py /opt/whisper_server.py
ENV HF_HOME=/models LD_LIBRARY_PATH=/usr/local/lib:/usr/local/cuda/lib64
CMD ["python3", "/opt/whisper_server.py"]
