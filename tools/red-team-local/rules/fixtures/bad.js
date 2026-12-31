// Intentional vulnerable patterns; every JS/TS rule in offline-rules.yaml must trigger here.

import { exec } from "child_process";
import cors from "cors";
import jwt from "jsonwebtoken";
import https from "https";

export function badExamples(db, id, el, userText, token, app) {
  db.query(`SELECT * FROM orders WHERE id = ${id}`);
  el.innerHTML = userText;
  exec(`wc -l ${userText}`);
  const payload = jwt.decode(token);
  const agent = new https.Agent({ rejectUnauthorized: false });
  app.use(cors({ origin: "*", credentials: true }));
  const fallback = process.env.SIGNING_SECRET || "dev-signing-secret-value";
  const exposed = process.env.NEXT_PUBLIC_SERVICE_ROLE;
  return [payload, agent, fallback, exposed];
}
