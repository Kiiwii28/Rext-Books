// The prompt tester dialog.
//
// Opened from a block's 🧪 Test button (only prose-style blocks get one — the
// app-parsed rules don't have a meaningful sample output). It shows, side by
// side, the *golden* prompt with a fixed sample generation, and an editable
// copy of the current prompt whose edits can be sent through the same sample
// request without saving anything. Closing copies the edited text back into
// the block's card in the list so "Save prompts" can persist it.

import { promptDemo, promptTest } from "./api.js";

let els = {};
let current = null;       // the block being tested
let applyText = null;     // writes the edited text back to the card
let requestSeq = 0;       // ignore stale responses when the dialog is re-used

export function mountPromptTest(refs) {
  els = refs;

  els.closeBtn.addEventListener("click", close);
  els.closeBtn2.addEventListener("click", close);
  els.backdrop.addEventListener("click", (e) => { if (e.target === els.backdrop) close(); });
  els.runBtn.addEventListener("click", runEdited);
  els.input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); runEdited(); }
  });

  // Capture phase + stopImmediatePropagation so Escape closes this dialog
  // without also closing the Settings modal underneath it.
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !els.backdrop.hidden) {
      close();
      e.stopImmediatePropagation();
    }
  }, true);
}

export function openPromptTest(block, text, onApply) {
  current = block;
  applyText = onApply || null;
  requestSeq += 1;
  const seq = requestSeq;

  els.title.textContent = `Test prompt — ${block.label}`;
  els.scenario.textContent = block.demoScenario
    ? `Shown against a fixed sample request: ${block.demoScenario}`
    : "";
  els.golden.textContent = block.default || "";
  els.input.value = text || block.value || block.default || "";
  els.goldenOut.textContent = "";
  els.out.textContent = "";
  els.status.textContent = "";
  els.model.textContent = "";
  els.goldenState.textContent = "generating…";
  els.runBtn.disabled = true;
  els.backdrop.hidden = false;

  (async () => {
    try {
      const res = await promptDemo(block.key);
      if (seq !== requestSeq) return;
      els.goldenOut.textContent = res.output || "";
      els.goldenState.textContent = res.truncated
        ? "using the golden prompt — cut off by the model"
        : "using the golden prompt — fixed";
      els.model.textContent = res.model ? `model: ${res.model}` : "";
    } catch (err) {
      if (seq !== requestSeq) return;
      els.goldenOut.textContent = `Could not generate a sample: ${err.message || err}`;
      els.goldenState.textContent = "";
    } finally {
      if (seq === requestSeq) els.runBtn.disabled = false;
    }
  })();
}

async function runEdited() {
  if (!current) return;
  const text = els.input.value;
  if (!text.trim()) {
    els.status.textContent = "The prompt is empty.";
    return;
  }
  const seq = requestSeq;
  els.runBtn.disabled = true;
  els.status.textContent = "Generating with your prompt…";
  try {
    const res = await promptTest(current.key, text);
    if (seq !== requestSeq) return;
    els.out.textContent = res.output || "";
    els.status.textContent = res.truncated
      ? "Generated with your edited prompt — the model cut the sample off early."
      : res.changed
        ? "Generated with your edited prompt."
        : "That's the golden text — the output is the same as the left-hand example.";
  } catch (err) {
    if (seq !== requestSeq) return;
    els.out.textContent = `Could not generate a sample: ${err.message || err}`;
    els.status.textContent = "";
  } finally {
    if (seq === requestSeq) els.runBtn.disabled = false;
  }
}

function close() {
  if (els.backdrop.hidden) return;
  // Hand the edited text back to the prompt card (not saved — "Save prompts"
  // still has to be pressed there), so a promising edit isn't lost.
  if (current && applyText) applyText(els.input.value);
  els.backdrop.hidden = true;
  current = null;
  applyText = null;
  requestSeq += 1;
}
