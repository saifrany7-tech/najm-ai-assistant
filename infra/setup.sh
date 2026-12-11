#!/bin/bash
# Runs once, as root, the first time the server boots (EC2 "user data").
# Log: /var/log/najm-setup.log   (view it with Session Manager)
set -euxo pipefail
exec > >(tee /var/log/najm-setup.log) 2>&1

APP_DIR=/opt/najm
# User data runs without a home folder, and the Ollama command needs one.
export HOME=/root

# 1. System packages
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3-venv python3-pip git curl unzip
snap install aws-cli --classic

# 2. Ollama (runs the AI models) from its official installer, then the two models
curl -fsSL https://ollama.com/install.sh | sh
systemctl enable --now ollama
until curl -s http://localhost:11434 >/dev/null; do sleep 2; done
ollama pull ${llm_model}
ollama pull bge-m3

# 3. The app code from GitHub
git clone ${repo_url} "$APP_DIR"
cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

# 4. Company documents from the private S3 bucket (read through the server's IAM role)
rm -rf documents
/snap/bin/aws s3 sync s3://${bucket} documents

# 5. Build the search index
.venv/bin/python ingest.py

# 6. Run the web app as a service (starts again by itself after a reboot)
useradd --system --home "$APP_DIR" najm || true
chown -R najm:najm "$APP_DIR"

cat > /etc/systemd/system/najm.service <<'UNIT'
[Unit]
Description=Najm Assistant (Streamlit)
After=network-online.target ollama.service
Requires=ollama.service

[Service]
User=najm
WorkingDirectory=/opt/najm
Environment=NAJM_LLM_MODEL=${llm_model}
ExecStart=/opt/najm/.venv/bin/streamlit run app.py --server.port 8501 --server.address 0.0.0.0 --server.headless true
Restart=always

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now najm
echo "NAJM SETUP DONE"
