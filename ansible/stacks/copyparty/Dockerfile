# The official image with HEIF thumbnails added. Its version is COPYPARTY_IMAGE in compose.yml; the iv image has ffmpeg,
# vips and libraw (video, AVIF and RAW thumbnails, NEF included).
ARG COPYPARTY_IMAGE
FROM ${COPYPARTY_IMAGE}

RUN apk add --no-cache py3-pip

# The rawpy install below is commented out; keep it, and ask the owner before deleting it.
# The official image makes RAW thumbnails (NEF etc.) with libraw directly: slower than rawpy but good quality.
# Sony .ARW thumbnails need rawpy. To switch rawpy on (also if RAW thumbnails are too slow): uncomment the
# next lines and rebuild (the compile takes many minutes on a Pi).
# RUN apk add --no-cache git cmake build-base python3-dev libraw-dev jpeg-dev zlib-dev && \
#     MAKEFLAGS="-j$(nproc)" python3 -m pip install --no-cache-dir --break-system-packages setuptools cython numpy && \
#     MAKEFLAGS="-j$(nproc)" python3 -m pip install --no-cache-dir --break-system-packages --no-build-isolation git+https://github.com/letmaik/rawpy.git

# Extra Pillow formats the official image leaves out because HEIF/HEIC cannot ship in it. pillow is pinned too:
# pillow-heif asks for a newer one than the image has, and pip would take the newest. Update the two together
# (https://pypi.org/project/pillow-heif/ names the pillow it needs).
RUN python3 -m pip install --no-cache-dir --break-system-packages \
    pillow-heif==1.9.0 \
    pillow==13.0.0

ENTRYPOINT ["python3", "-m", "copyparty", "-c", "/etc/copyparty/copyparty.conf", "-c", "/etc/copyparty/extra.conf"]
