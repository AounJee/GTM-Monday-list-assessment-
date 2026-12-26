// Server-only access to the database. The secret key is read here and never
// sent to the browser: only app/page.js and the API route import this file.
import fs from "node:fs";
import path from "node:path";

const AGENCY_NAME = process.env.AGENCY_NAME || "Northbeam Talent";
const ACTIONS = ["approve", "send_back", "rewrite"];

// Keys live in the project's .env, one folder above web/.
function env(name) {
  if (process.env[name]) return process.env[name];
  for (const file of [".env", "../.env"]) {
    const full = path.join(process.cwd(), file);
    if (!fs.existsSync(full)) continue;
    for (const line of fs.readFileSync(full, "utf8").replace(/^\uFEFF/, "").split(/\r?\n/)) {
      const match = line.match(/^\s*([A-Z_]+)\s*=\s*(.*)\s*$/);
      if (match && match[1] === name && match[2]) return match[2].replace(/^["']|["']$/g, "");
    }
  }
  throw new Error(`${name} is missing. Add it to the .env file in the project folder.`);
}

async function rest(table, { query = {}, method = "GET", body } = {}) {
  const url = new URL(`${env("SUPABASE_URL").replace(/\/$/, "")}/rest/v1/${table}`);
  for (const [key, value] of Object.entries(query)) url.searchParams.set(key, value);
  const key = env("SUPABASE_SERVICE_KEY");
  const response = await fetch(url, {
    method,
    cache: "no-store",
    headers: { apikey: key, "Content-Type": "application/json", Prefer: "return=representation" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error(`Database ${method} ${table} failed (${response.status}): ${await response.text()}`);
  return response.json();
}

async function agency() {
  const rows = await rest("agencies", { query: { select: "id,name", name: `eq.${AGENCY_NAME}` } });
  if (!rows.length) throw new Error(`No agency called ${AGENCY_NAME}. Run supabase/schema.sql first.`);
  return rows[0];
}

// The latest week's ranked accounts for one agency, each with its decisions (newest first).
export async function loadWeek() {
  const { id: agencyId, name } = await agency();
  const scope = { agency_id: `eq.${agencyId}` };
  const latest = await rest("accounts", {
    query: { ...scope, rank: "not.is.null", select: "week_start", order: "week_start.desc", limit: "1" },
  });
  if (!latest.length) return { agency: name, week: null, accounts: [] };
  const week = latest[0].week_start;

  const accounts = await rest("accounts", {
    query: { ...scope, week_start: `eq.${week}`, rank: "not.is.null", order: "rank.asc", select: "*" },
  });
  const inList = (ids) => `in.(${ids.join(",")})`;
  const [companies, decisions] = await Promise.all([
    rest("companies", { query: { ...scope, id: inList(accounts.map((a) => a.company_id)), select: "id,name,sector,hq" } }),
    rest("decisions", { query: { ...scope, account_id: inList(accounts.map((a) => a.id)), order: "decided_at.desc", select: "*" } }),
  ]);
  const companyById = Object.fromEntries(companies.map((c) => [c.id, c]));
  return {
    agency: name,
    week,
    accounts: accounts.map((account) => ({
      ...account,
      company: companyById[account.company_id] || { name: "Unknown company" },
      decisions: decisions.filter((d) => d.account_id === account.id),
    })),
  };
}

// Store one decision. Decisions are only ever added, so the history stays readable.
export async function saveDecision({ accountId, action, comment = "", rewrite = "", decidedBy = "" }) {
  comment = String(comment).trim();
  rewrite = String(rewrite).trim();
  decidedBy = String(decidedBy).trim().slice(0, 60);
  if (!ACTIONS.includes(action)) throw new Error("Choose approve, send back or rewrite.");
  if (!decidedBy) throw new Error("Say who is reviewing first.");
  if (action === "send_back" && !comment) throw new Error("A comment is needed to send a message back.");
  if (action === "rewrite" && !rewrite) throw new Error("Write your version first.");

  const { id: agencyId } = await agency();
  // The account must belong to this agency. Its current message hash is stored with
  // the decision, so the page can tell later if the message changed after it.
  const accounts = await rest("accounts", {
    query: { agency_id: `eq.${agencyId}`, id: `eq.${accountId}`, select: "id,message_hash" },
  });
  if (!accounts.length) throw new Error("That account was not found.");
  const [saved] = await rest("decisions", {
    method: "POST",
    body: {
      agency_id: agencyId, account_id: accountId, action, decided_by: decidedBy,
      comment: action === "send_back" ? comment : "",
      rewrite: action === "rewrite" ? rewrite : "",
      message_hash: accounts[0].message_hash,
    },
  });
  return saved;
}
