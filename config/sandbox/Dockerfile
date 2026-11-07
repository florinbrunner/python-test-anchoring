FROM python:3.12.16-slim@sha256:c61cffc3bacb94ed026ff8b45d5114b7693dd0420baca0a1ace0e3d0ce9035fd
LABEL org.gatech.team18.task="T002"
COPY requirements.txt /opt/team18/requirements.txt
RUN python -m pip install --require-hashes --no-cache-dir --only-binary=:all: -r /opt/team18/requirements.txt
COPY probe.py /opt/team18/probe.py
COPY toy_runner.py implementation.py.txt test_suite.py.txt /opt/team18/
ENV PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 GPG_KEY= PYTHON_SHA256= PYTHON_VERSION=3.12.16
USER 65532:65532
WORKDIR /tmp
ENTRYPOINT ["/usr/bin/env"]
