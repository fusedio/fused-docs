#!/usr/bin/env node
const fs = require("fs");
const path = require("path");

const API = "https://www.fused.io/server/v1";
const LINK =
  /(?:\]\(|\b(?:href|src|url)=["'{]+|fused\.load(?:_async)?\(\s*["'])(https?:\/\/(?:[^\s"'`()]|\([^\s"'`()]*\))+)/g;
const PLACEHOLDER = /YOUR_|MY_|example\.com|github\.com\/org\/|[{}<>…]|\.{3}/;
const UUID = /[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/;
const FORBIDDEN_MEANS_GONE = /(?:^|\.)(?:fused\.io|udf\.ai|amazonaws\.com)$/;

async function request(url, attempt = 1) {
  let failure;
  try {
    const res = await fetch(url, {
      headers: { "User-Agent": "Mozilla/5.0 (docs link check)" },
      signal: AbortSignal.timeout(30000),
    });
    if (res.status !== 429 && res.status < 500) return res;
    await res.body?.cancel();
    failure = new Error(`returned ${res.status}`);
  } catch (error) {
    const code = error.cause?.code;
    if (code === "ENOTFOUND") return { status: 404 };
    if (error.cause?.message === "redirect count exceeded")
      return { status: 200 };
    failure = new Error(code || error.message);
  }
  if (attempt === 3) throw failure;
  await new Promise((resolve) => setTimeout(resolve, attempt * 4000));
  return request(url, attempt + 1);
}

async function isDead(url) {
  const { status, body } = await request(url);
  await body?.cancel();
  const gone = FORBIDDEN_MEANS_GONE.test(new URL(url).hostname)
    ? [401, 403, 404, 410, 422]
    : [404, 410];
  return gone.includes(status);
}

async function findProblem(url) {
  const { hostname, pathname } = new URL(url);
  if (/(?:^|\.)fused\.io$/.test(hostname)) {
    const [, page, target] =
      pathname.match(/^\/(canvas|share|workbench)\/(.+?)\/?$/) || [];
    if (page === "workbench" && target.includes("catalog/")) {
      const id = target.match(UUID)?.[0];
      return (
        (await isDead(`${API}/udf/public/by-id/${id}`)) &&
        "not in the public catalog"
      );
    }
    if (page === "canvas" || page === "share") {
      const [token, node] = (
        page === "canvas" ? [target] : target.split("/")
      ).map(decodeURIComponent);
      const res = await request(`${API}/collection/by-token/${token}`);
      if (!res.ok) return "canvas is not shared publicly";
      const { udfs } = await res.json();
      return (
        node &&
        !udfs.some((udf) => udf.slug === node) &&
        `canvas has no node named ${node}`
      );
    }
  }
  return (await isDead(url)) && "dead";
}

const links = new Map();
for (const name of fs.readdirSync("docs", { recursive: true })) {
  if (!/\.mdx?$/.test(name)) continue;
  const text = fs
    .readFileSync(path.join("docs", name), "utf8")
    .replace(/\{\/\*[\s\S]*?\*\/\}/g, "");
  for (const [, url] of text.matchAll(LINK)) {
    if (!PLACEHOLDER.test(url))
      links.set(url, (links.get(url) || new Set()).add(name));
  }
}

async function main() {
  const dead = [];
  const unchecked = [];
  const queue = [...links];
  const worker = async () => {
    for (let next; (next = queue.pop());) {
      const [url, files] = next;
      const line = (reason) =>
        `- ${url}: ${reason} (${[...files].sort().join(", ")})`;
      try {
        const problem = await findProblem(url);
        if (problem) dead.push(line(problem));
      } catch (error) {
        unchecked.push(line(error.message));
      }
    }
  };
  await Promise.all(Array.from({ length: 16 }, worker));
  if (dead.length)
    console.log(["## Dead links", ...dead.sort(), ""].join("\n"));
  if (unchecked.length)
    console.log(["## Could not check", ...unchecked.sort()].join("\n"));
}

main();
