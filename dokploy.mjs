// dokploy.mjs <app> : imports proposed/<app> into a fresh Dokploy on this machine, deploys it, creates an account,
// removes the containers, deploys again and signs in again.
import { randomUUID } from "node:crypto";
import { readFileSync, appendFileSync } from "node:fs";
import { execSync, spawnSync } from "node:child_process";

const app = process.argv[2], HOST = "http://localhost:3000";
let cookie = "";
async function send(path, body) {
  const r = await fetch(HOST + path, { method: body ? "POST" : "GET", headers: { origin: HOST, "content-type": "application/json", cookie }, body: body && JSON.stringify(body) });
  const text = await r.text();
  if (!r.ok) throw new Error(`${path}: ${r.status} ${text.slice(0, 600)}`);
  const c = r.headers.getSetCookie().map((x) => x.split(";")[0]);
  if (c.length) cookie = c.join("; ");
  return text ? JSON.parse(text) : null;
}
const call = async (n, i) => (await send(`/api/trpc/${n}`, { json: i }))?.result?.data?.json;
const read = async (n, i) => (await send(`/api/trpc/${n}?input=${encodeURIComponent(JSON.stringify({ json: i }))}`)).result.data.json;
const wait = (s) => new Promise((d) => setTimeout(d, s * 1000));
const sh = (c) => execSync(c, { encoding: "utf8" }).trim();

await send("/api/auth/sign-up/email", { email: "ci@example.com", password: `Aa1!${randomUUID()}`, name: "CI", lastName: "CI" });
const { environment } = await call("project.create", { name: "ci", description: "" });
const file = (n) => readFileSync(new URL(`proposed/${app}/${n}`, import.meta.url), "utf8");
const base64 = Buffer.from(JSON.stringify({ compose: file("docker-compose.yml"), config: file("template.toml") })).toString("base64");
const made = await call("compose.create", { name: app, appName: app, environmentId: environment.environmentId, composeType: "docker-compose" });
await call("compose.import", { composeId: made.composeId, base64 });

let host, appEnv;
async function deploy(round) {
  const before = new Set((await read("deployment.allByCompose", { composeId: made.composeId })).map((d) => d.deploymentId));
  await call("compose.deploy", { composeId: made.composeId });
  let c, d;
  for (let i = 0; i < 180; i++) {
    await wait(5);
    d = (await read("deployment.allByCompose", { composeId: made.composeId })).find((x) => !before.has(x.deploymentId));
    if (d && ["done", "error"].includes(d.status)) break;
  }
  c = await read("compose.one", { composeId: made.composeId });
  host = c.domains[0].host;
  appEnv = c.env;
  console.log(`${round}: Dokploy ${sh("sudo docker service inspect dokploy --format '{{.Spec.TaskTemplate.ContainerSpec.Image}}'").split("@")[0]}, deployment ${d?.status}, address http://${host}`);
  if (d?.status !== "done") throw new Error("deployment did not finish");
  if (round === "first") execSync(`echo "127.0.0.1 ${host}" | sudo tee -a /etc/hosts`);
  const t = Date.now(); let status;
  for (let i = 0; i < 120; i++) {
    status = await fetch(`http://${host}/`).then((r) => r.status, () => 0);
    if (status >= 200 && status < 400) break;
    await wait(5);
  }
  console.log(`${round}: answers ${status} after ${Math.round((Date.now() - t) / 1000)} s`);
}
const step = (what) => {
  const r = spawnSync("python3", ["app.py", app, what], { stdio: "inherit", env: { ...process.env, BASE: `http://${host}`, APP_ENV: appEnv } });
  if (r.status) { console.log(sh("sudo docker ps -a")); throw new Error(`${what} failed`); }
};
const memory = () => console.log(sh("sudo docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'") + "\n" + sh("free -m | sed -n 2p") + "\nstopped for memory: " + sh("sudo dmesg | grep -ci 'out of memory' || true"));
await deploy("first"); await wait(20); step("make"); memory();
const mine = sh(`sudo docker ps -aq --filter label=com.docker.compose.project=${made.appName}`).split("\n").filter(Boolean);
if (!mine.length) throw new Error("no containers of the app found");
console.log(`removed ${sh(`sudo docker rm -f ${mine.join(" ")}`).split("\n").length} container(s), volumes kept`);
await deploy("second"); await wait(20); step("check"); memory();
console.log(sh("sudo docker ps --format '{{.Image}} {{.Status}}'"));
console.log(`RESULT ${app} in Dokploy: passed`);
