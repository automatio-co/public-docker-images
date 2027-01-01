const { io } = require("socket.io-client");
const [, , url, what, u, p] = process.argv;
const s = io(url, { rejectUnauthorized: false });
const ask = (...a) => new Promise((r, j) => { setTimeout(() => j(new Error("no answer " + a[0])), 30000); s.emit(...a, r); });
s.on("connect", async () => { try {
  if (what === "make") console.log("setup", (await ask("setup", u, p)).ok);
  const l = await ask("login", { username: u, password: p, token: "" }); console.log("login", l.ok);
  let list; s.on("monitorList", (m) => { list = m; });
  if (what === "make") { const m = await ask("add", { type: "http", name: "Kept", url: "https://example.com", method: "GET", interval: 60, retryInterval: 60, resendInterval: 0, maxretries: 0, timeout: 48, notificationIDList: {}, accepted_statuscodes: ["200-299"], maxredirects: 10, kafkaProducerBrokers: [], kafkaProducerSaslOptions: {}, conditions: [], rabbitmqNodes: [] }); console.log("monitor", m.ok, m.msg); }
  await ask("getMonitorList"); await new Promise((r) => setTimeout(r, 3000));
  const n = Object.values(list || {}).map((m) => m.name); console.log("monitors", n.join()); process.exit(l.ok && n.includes("Kept") ? 0 : 1);
} catch (e) { console.log(String(e)); process.exit(1); } });
s.on("connect_error", (e) => { console.log("connect_error", e.message); process.exit(1); });
