"""Safe equivalents; zero rules in offline-rules.yaml should trigger here."""

import os
import subprocess
import jwt
import requests
import yaml
from fastapi.middleware.cors import CORSMiddleware
from flask import render_template_string
from markupsafe import Markup


def good_examples(cursor, user_input, token, key, url, app, raw_text):
    cursor.execute("SELECT * FROM items WHERE name = ?", (user_input,))
    render_template_string("<p>Static page</p>")
    Markup("<strong>Static label</strong>")
    subprocess.run(["echo", user_input], shell=False)
    jwt.decode(token, key, algorithms=["HS256"])
    requests.get(url, verify=True)
    app.add_middleware(CORSMiddleware, allow_origins=["https://app.example.com"], allow_credentials=True)
    secret = os.environ["JWT_SECRET"]
    yaml.load(raw_text, Loader=yaml.SafeLoader)
    yaml.safe_load(raw_text)
    return secret
