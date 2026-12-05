# Python and restic, nothing else: the app shells out to restic for every read (app.py).
ARG RESTIC_IMAGE
ARG PYTHON_IMAGE
FROM ${RESTIC_IMAGE} AS restic

FROM ${PYTHON_IMAGE}
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
WORKDIR /app
COPY app.py pico.min.css ./
EXPOSE 8080
CMD ["python3", "app.py"]
