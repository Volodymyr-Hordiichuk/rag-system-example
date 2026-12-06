// Browser logic: send the question to Flask, show the answer and the "under the hood" trace.
// Compiled to app.js by the Dockerfile (tsc).

interface Hit { score: number; payload: { title: string; page: number; text: string } }
interface Facts { entities: string[]; sparql: string[]; facts: string[] }
interface Step { step: string; where: string; ms: number; request: unknown; response: unknown }
interface Result { question: string; answer: string; hits: Hit[]; kg: Facts; trace: Step[] }

const $ = <T extends HTMLElement>(sel: string) => document.querySelector(sel) as T;
const messages = $<HTMLDivElement>("#messages");
const input = $<HTMLInputElement>("#question");
const form = $<HTMLFormElement>("#ask");

const esc = (s: string) =>
  s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

// tabs
document.querySelectorAll<HTMLButtonElement>(".tab-btn").forEach((btn) =>
  btn.addEventListener("click", () => showTab(btn.dataset.tab!)));

function showTab(name: string) {
  document.querySelectorAll(".tab-btn, .tab").forEach((el) =>
    el.classList.toggle("active", (el as HTMLElement).dataset.tab === name || el.id === name));
}

// example questions
document.querySelectorAll<HTMLButtonElement>(".examples button").forEach((btn) =>
  btn.addEventListener("click", () => { input.value = btn.textContent ?? ""; form.requestSubmit(); }));

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = input.value.trim();
  if (!question) return;
  $("#welcome")?.remove();
  input.value = "";
  form.classList.add("busy");
  add(`<div class="msg user">${esc(question)}</div>`);
  const thinking = add(`<div class="msg bot thinking"><span></span><span></span><span></span><em>0 s</em></div>`);
  const started = Date.now();
  const timer = setInterval(() => {
    thinking.querySelector("em")!.textContent = `${Math.round((Date.now() - started) / 1000)} s`;
  }, 500);
  try {
    const res = await fetch("/api/ask", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }),
    });
    if (!res.ok) throw new Error(`server answered ${res.status}`);
    const data: Result = await res.json();
    thinking.replaceWith(answerCard(data));
    renderTrace(data);
  } catch (err) {
    thinking.replaceWith(el(`<div class="msg bot error">Something went wrong: ${esc(String(err))}</div>`));
  } finally {
    clearInterval(timer);
    form.classList.remove("busy");
    input.focus();
  }
});

function el(html: string): HTMLElement {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild as HTMLElement;
}

function add(html: string): HTMLElement {
  const node = messages.appendChild(el(html));
  node.scrollIntoView({ behavior: "smooth", block: "end" });
  return node;
}

// light Markdown: **bold**, line breaks, and [1] / [KG] citations as badges
function format(text: string, hits: Hit[]): string {
  return esc(text)
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/\[KG\]/g, '<span class="cite kg" title="Knowledge graph (ontology)">KG</span>')
    .replace(/\[(\d+)\]/g, (m, n) => {
      const h = hits[Number(n) - 1];
      return h ? `<span class="cite" title="${esc(h.payload.title)}, page ${h.payload.page}">${n}</span>` : m;
    })
    .replace(/\n/g, "<br>");
}

function answerCard(d: Result): HTMLElement {
  const sources = d.hits.map((h, i) => `
    <div class="source">
      <div class="source-head"><span class="cite">${i + 1}</span><b>${esc(h.payload.title)}</b>
        <span class="score">${Math.round(h.score * 100)}%</span></div>
      <small>page ${h.payload.page}</small>
      <p>${esc(h.payload.text.slice(0, 260))}…</p>
    </div>`).join("");
  const facts = d.kg.facts.map((f) =>
    `<span class="fact ${f.endsWith("(inferred)") ? "inferred" : ""}">${esc(f.replace(" (inferred)", ""))}</span>`).join("");
  return el(`
    <div class="msg bot">
      <div class="answer">${format(d.answer, d.hits)}</div>
      <details><summary>📄 ${d.hits.length} sources · 🧠 ${d.kg.facts.length} ontology facts</summary>
        <div class="sources">${sources}</div>
        <h4>Knowledge graph facts <small>(dashed = inferred by the reasoner)</small></h4>
        <div class="facts">${facts || '<span class="muted">no ontology entity in the question</span>'}</div>
      </details>
      <button class="link" type="button">🔬 See how this answer was made</button>
    </div>`);
}

messages.addEventListener("click", (e) => {
  if ((e.target as HTMLElement).matches("button.link")) showTab("hood");
});

// JSON with colours: keys, strings, numbers, booleans
function highlight(value: unknown): string {
  return esc(JSON.stringify(value, null, 2)).replace(
    /(&quot;(?:[^&]|&(?!quot;))*?&quot;)(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/g,
    (m, str, colon, lit) =>
      str ? `<span class="${colon ? "k" : "s"}">${str}</span>${colon ?? ""}`
        : lit ? `<span class="b">${m}</span>` : `<span class="n">${m}</span>`);
}

function renderTrace(d: Result) {
  const total = d.trace.reduce((sum, s) => sum + s.ms, 0);
  const kind = (where: string) => (where.includes("qdrant") ? "qdrant" : where.includes("ollama") ? "ollama" : "rdflib");
  $("#trace").innerHTML = `
    <div class="trace-head"><h2>“${esc(d.question)}”</h2><span class="total">${(total / 1000).toFixed(1)} s total</span></div>
    ${d.trace.map((s, i) => `
      <div class="step ${kind(s.where)}">
        <div class="num">${i + 1}</div>
        <div class="body">
          <div class="step-head"><b>${esc(s.step.replace(/^\d+\.\s*/, ""))}</b><span class="ms">${s.ms} ms</span></div>
          <code class="where">${esc(s.where)}</code>
          <details><summary>Request & response</summary>
            <div class="cols">
              <div><h5>➡ Request</h5><pre>${highlight(s.request)}</pre></div>
              <div><h5>⬅ Response</h5><pre>${highlight(s.response)}</pre></div>
            </div>
          </details>
        </div>
      </div>`).join("")}`;
}
