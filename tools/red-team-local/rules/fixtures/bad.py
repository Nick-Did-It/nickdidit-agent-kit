"""Intentional vulnerable patterns; every Python rule in offline-rules.yaml must trigger here."""

import os
import subprocess
import jwt
import requests
import yaml
from fastapi.middleware.cors import CORSMiddleware
from flask import render_template_string
from markupsafe import Markup


def bad_examples(cursor, user_input, token, url, app, raw_text):
    cursor.execute(f"SELECT * FROM items WHERE name = '{user_input}'")
    render_template_string(user_input)
    Markup(user_input)
    os.system(f"ls {user_input}")
    subprocess.run(f"echo {user_input}", shell=True)
    jwt.decode(token, options={"verify_signature": False})
    requests.get(url, verify=False)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)
    secret = os.environ.get("JWT_SECRET", "fallback-dev-secret-value")
    yaml.load(raw_text)
    return secret
