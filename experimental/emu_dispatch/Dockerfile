FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake ninja-build ca-certificates \
    libboost-program-options-dev libboost-serialization-dev \
    python3 python3-venv && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY . .
RUN cmake -S . -B /build -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DDR_EVT_WITH_SER20=OFF -DDR_EVT_WITH_UNIT_TESTING=OFF \
    -DDR_EVT_ENABLE_PROTOBUF=OFF -DDR_EVT_ENABLE_GRPC=OFF \
    -DDR_EVT_BUILD_PYTHON=OFF \
    && cmake --build /build --target emu_dispatch_endpoint-bin -j2
RUN python3 -m venv /opt/emu-venv \
    && /opt/emu-venv/bin/pip install --no-cache-dir -r experimental/emu_dispatch/requirements.txt
ENV PATH="/opt/emu-venv/bin:$PATH"
ENV EMU_CPP_ENDPOINT=/build/emu_dispatch_endpoint
WORKDIR /src/experimental/emu_dispatch
CMD ["python", "-m", "unittest", "discover", "-s", "tests", "-v"]
