FROM alpine:latest

LABEL maintainer="ysde108@gmail.com"

ENV RESTORE=false
ENV ARCHIVE_FILE=""

RUN echo "@edge http://dl-cdn.alpinelinux.org/alpine/edge/community" >> /etc/apk/repositories \
    && apk --no-cache add python3-dev libffi-dev gcc libc-dev py3-pip py3-cffi py3-cryptography ca-certificates bash

WORKDIR /opt/grafana-backup-tool
ADD . /opt/grafana-backup-tool

RUN chmod -R a+r /opt/grafana-backup-tool \
 && find /opt/grafana-backup-tool -type d -print0 | xargs -0 chmod a+rx

# Use a virtual environment to satisfy PEP 668 (externally managed environments)
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
RUN pip --no-cache-dir install .

# Ensure the CLI is discoverable regardless of PATH overrides
RUN ln -sf /opt/venv/bin/grafana-backup /usr/local/bin/grafana-backup

RUN chown -R 1337:1337 /opt/grafana-backup-tool
USER 1337
CMD ["/bin/sh","-c","if [ \"$RESTORE\" = true ]; then if [ ! -z \"$AWS_S3_BUCKET_NAME\" ] || [ ! -z \"$AZURE_STORAGE_CONTAINER_NAME\" ] || [ ! -z \"$GCS_BUCKET_NAME\" ]; then grafana-backup restore $ARCHIVE_FILE; else grafana-backup restore _OUTPUT_/$ARCHIVE_FILE; fi else grafana-backup save; fi"]
