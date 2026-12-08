# Pinned to the latest stable FreeCAD 1.1.4 AppImage release.
# The version and SHA-256 are deliberately fixed for reproducible builds.
FROM python:3.12-slim-bookworm

ARG FREECAD_VERSION=1.1.4
ARG FREECAD_APPIMAGE_SHA256=f6dc6ba676e5ac96a565ebc8d657232f94c6158e85b4352141bd1a46f6b43434
ARG FREECAD_APPIMAGE_URL=https://github.com/FreeCAD/FreeCAD/releases/download/1.1.4/FreeCAD_1.1.4-Linux-x86_64-py311.AppImage

ENV DEBIAN_FRONTEND=noninteractive \
    QT_QPA_PLATFORM=offscreen \
    FREECAD_VERSION=${FREECAD_VERSION} \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl libfuse2 libgl1 libglib2.0-0 libxrender1 libxext6 \
      libsm6 libice6 libx11-6 libxcb-cursor0 libfontconfig1 libdbus-1-3 \
      libxkbcommon0 libxkbcommon-x11-0 libxi6 libxrandr2 libxinerama1 \
      libxcursor1 libxcomposite1 libxdamage1 libxfixes3 libxtst6 libnss3 \
      libasound2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/freecad
RUN curl --fail --location --retry 3 --output FreeCAD.AppImage "${FREECAD_APPIMAGE_URL}" \
    && echo "${FREECAD_APPIMAGE_SHA256}  FreeCAD.AppImage" | sha256sum --check - \
    && chmod +x FreeCAD.AppImage \
    && ./FreeCAD.AppImage --appimage-extract \
    && mv squashfs-root /opt/freecad/appdir \
    && rm FreeCAD.AppImage

COPY cad-service-freecad/requirements.txt /opt/sahaab/requirements.txt
RUN pip install --no-cache-dir -r /opt/sahaab/requirements.txt

COPY cad-service-freecad/engine/ /opt/sahaab/engine/
COPY cad-service-freecad/tests/ /opt/sahaab/tests/
COPY cad-service-freecad/scripts/ /opt/sahaab/scripts/
COPY cad-service-freecad/worker.py /opt/sahaab/worker.py
COPY freecad/*.FCStd /opt/sahaab/reference-models/

RUN chmod +x /opt/sahaab/scripts/freecadcmd.sh \
    && sh -n /opt/sahaab/scripts/freecadcmd.sh \
    && groupadd --system --gid 10001 sahaab \
    && useradd --system --uid 10001 --gid 10001 --create-home --home-dir /home/sahaab sahaab \
    && chown -R sahaab:sahaab /opt/sahaab /home/sahaab

WORKDIR /opt/sahaab
ENV HOME=/home/sahaab \
    PYTHONPATH=/opt/sahaab/engine \
    FREECADCMD=/opt/sahaab/scripts/freecadcmd.sh
USER sahaab
CMD ["python", "-m", "pytest", "-q", "tests"]
