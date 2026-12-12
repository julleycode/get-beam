const fs = require("fs");
const j = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const ANSI = new RegExp(String.fromCharCode(27) + "\\[[0-9;]*m", "g");
const out = [];
function walk(s, file) {
  for (const sp of s.specs || []) {
    for (const t of sp.tests || []) {
      const r = (t.results || [])[0] || {};
      if (sp.ok === false || r.status === "failed" || r.status === "timedOut") {
        out.push({
          file,
          line: sp.line,
          title: sp.title,
          status: r.status,
          dur: r.duration,
          err: (r.error && (r.error.message || "")) || "",
        });
      }
    }
  }
  for (const c of s.suites || []) walk(c, c.file || file);
}
for (const s of j.suites || []) walk(s, s.file || "");
console.log("TOTAL FAILURES: " + out.length);
out.forEach((f, i) => {
  console.log("\n===== [" + (i + 1) + "] " + f.file + ":" + f.line + " =====");
  console.log("TITLE: " + f.title);
  console.log("STATUS: " + f.status + "  DUR: " + Math.round(f.dur / 1000) + "s");
  const lines = f.err.replace(ANSI, "").split("\n").slice(0, Number(process.argv[3] || 12));
  console.log("ERROR:\n" + lines.join("\n"));
});
