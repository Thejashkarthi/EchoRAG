"""
ssl_fix.py
Run this ONCE to permanently patch the SSL cert store for HuggingFace downloads.
Usage: python ssl_fix.py
"""
import subprocess, sys, certifi, os

ca_bundle = certifi.where()
print(f"Certifi CA bundle: {ca_bundle}")

# Write a .pth file to set SSL env vars on every Python startup
site_packages = subprocess.check_output(
    [sys.executable, "-c", "import site; print(site.getusersitepackages())"],
    text=True
).strip()

pth_content = f"""
import os
os.environ.setdefault('REQUESTS_CA_BUNDLE', r'{ca_bundle}')
os.environ.setdefault('SSL_CERT_FILE', r'{ca_bundle}')
os.environ.setdefault('CURL_CA_BUNDLE', r'{ca_bundle}')
"""

pth_path = os.path.join(site_packages, "ssl_fix.pth")
os.makedirs(site_packages, exist_ok=True)
with open(pth_path, "w") as f:
    f.write(pth_content)

print(f"SSL fix written to: {pth_path}")
print("SSL fix applied permanently. Restart Python and retry ingestion.")
