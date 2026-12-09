# The official image with HEIF and AVIF thumbnails added. Its version is COPYPARTY_IMAGE in compose.yml.j2; the iv image
# has ffmpeg, vips, pyvips and libraw (RAW thumbnails, including NEF).
ARG COPYPARTY_IMAGE
FROM ${COPYPARTY_IMAGE}

# ffmpeg: video and audio thumbnails. vips: image processing (HEIF, AVIF, JXL). libraw: RAW decoding.
# build-base, python3-dev: for Python packages without prebuilt wheels.
RUN apk add --no-cache \
    ffmpeg \
    vips-dev \
    libraw-dev \
    build-base \
    python3-dev \
    py3-cffi \
    jpeg-dev \
    zlib-dev \
    libheif-dev \
    libwebp-dev \
    py3-pip
    # git and cmake are needed only to compile rawpy; see the rawpy block below
    # git \
    # cmake

# The rawpy install below is commented out; keep it, and ask the owner before deleting it.
# The official image makes RAW thumbnails (NEF etc.) with libraw directly: slower than rawpy but good quality.
# Sony .ARW thumbnails need rawpy. To switch rawpy on (also if RAW thumbnails are too slow): uncomment the
# next two lines, and the git and cmake packages above (plus the "\" after py3-pip), and rebuild (the
# rawpy compile takes many minutes on a Pi).
# RUN MAKEFLAGS="-j$(nproc)" python3 -m pip install --no-cache-dir --break-system-packages setuptools cython numpy && \
#     MAKEFLAGS="-j$(nproc)" python3 -m pip install --no-cache-dir --break-system-packages --no-build-isolation git+https://github.com/letmaik/rawpy.git

# Extra Pillow formats the official image leaves out because HEIF/HEIC cannot ship in it. pillow is pinned too:
# pillow-heif asks for a newer one than the image has, and pip would take the newest. Update the three together
# (https://pypi.org/project/pillow-heif/ names the pillow it needs).
RUN python3 -m pip install --no-cache-dir --break-system-packages \
    pillow-heif==1.9.0 \
    pillow-avif-plugin==1.6.0 \
    pillow==13.0.0

ENTRYPOINT ["python3", "-m", "copyparty", "-c", "/cfg/copyparty.conf", "-c", "/cfg/extra.conf"]
