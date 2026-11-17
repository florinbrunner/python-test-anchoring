FROM team18-development-small-batch01-dependencies:c49a3e52d4ec5074
COPY requirements.txt /opt/team18/requirements.txt
COPY probe.py restricted_entry.py /opt/team18/
COPY src /opt/team18/src
COPY config /opt/team18/config
