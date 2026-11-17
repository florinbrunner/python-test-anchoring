FROM team18-development-materials-batch02-dependencies:beddd96a366cef61
COPY requirements.txt /opt/team18/requirements.txt
COPY probe.py restricted_entry.py /opt/team18/
COPY src /opt/team18/src
COPY config /opt/team18/config
