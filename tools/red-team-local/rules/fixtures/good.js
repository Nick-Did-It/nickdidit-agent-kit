// Safe equivalents; zero rules in offline-rules.yaml should trigger here.

import { execFile } from "child_process";
import cors from "cors";
import jwt from "jsonwebtoken";
import https from "https";

export function goodExamples(db, id, el, userText, token, secret, app) {
  db.query("SELECT * FROM orders WHERE id = $1", [id]);
  el.textContent = userText;
  execFile("wc", ["-l", userText]);
  const payload = jwt.verify(token, secret);
  const agent = new https.Agent({ rejectUnauthorized: true });
  app.use(cors({ origin: ["https://app.example.com"], credentials: true }));
  const signingKey = process.env.SIGNING_SECRET;
  return [payload, agent, signingKey];
}
