import { icon, illustration } from "./art.js";

const $ = (id) => document.getElementById(id);
const el = (tag, cls = "", text = "") => {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  return node;
};
const uiIcon = (name) => {
  const node = el("i");
  node.innerHTML = icon(name);
  return node;
};
const button = (label, action, cls = "", symbol) => {
  const node = el("button", cls, cls === "icon" ? "" : label);
  node.setAttribute("aria-label", label);
  node.title = label;
  node.onclick = action;
  if (symbol) node.prepend(uiIcon(symbol));
  return node;
};
for (const node of document.querySelectorAll("[data-icon]")) {
  node.innerHTML = icon(node.dataset.icon);
  if (node.ariaLabel) node.title = node.ariaLabel;
}
$("hero").innerHTML = illustration();
const modal = $("modal"),
  details = $("details"),
  field = $("question");
let library = [],
  chats = [],
  selected = new Set(),
  turns = [],
  chat = null;
let model = "",
  busy = false,
  timer,
  revision = 0;

function notify(message, persistent = false) {
  clearTimeout(timer);
  $("toast").textContent = message;
  $("toast").hidden = !message;
  if (!persistent) timer = setTimeout(() => ($("toast").hidden = true), 4200);
}
function show(title, ...nodes) {
  modal.querySelector("h2").textContent = title;
  details.replaceChildren(...nodes);
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
modal.querySelector("button").onclick = () => modal.close();
modal.onclick = (event) => {
  if (event.target === modal && !modal.matches(":hover")) modal.close();
};
async function request(path, options = {}) {
  const res = await fetch("/api/" + path, {
    ...options,
    headers: { "X-Folio": "1", ...options.headers },
  });
  const result = await res.json();
  if (!res.ok)
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Check the input and try again.",
    );
  return result;
}
window.addEventListener("unhandledrejection", (e) => {
  if (modal.open) modal.close();
  notify(e.reason.message || "Could not reach Folio.");
});

const mobile = () => matchMedia("(max-width:980px)").matches;
function closeNav() {
  document.body.classList.remove("open");
}
$("menu").onclick = () => {
  document.body.classList.remove("collapsed");
  if (mobile()) document.body.classList.add("open");
};
$("collapse").onclick = () =>
  mobile() ? closeNav() : document.body.classList.add("collapsed");
$("shade").onclick = closeNav;
function reset() {
  if (busy) return;
  revision++;
  chat = null;
  turns = [];
  field.value = "";
  closeNav();
  render();
  field.focus();
}
$("new").onclick = reset;
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeNav();
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    modal.close();
    reset();
  }
});

async function load(first = false) {
  const data = await request("workspace");
  library = data.sources;
  chats = data.chats;
  model = data.model;
  $("status").lastChild.textContent = model ? "Local LLM" : "Local AI";
  const hasUploads = library.some((f) => !f.sample);
  selected = new Set(
    library
      .filter((f) => (first ? !hasUploads || !f.sample : selected.has(f.id)))
      .map((f) => f.id),
  );
  if (chat && !chats.some((c) => c.id === chat)) {
    chat = null;
    turns = [];
  }
  render();
}

function badge(file) {
  const type = file.name.split(".").pop().toLowerCase();
  return el(
    "span",
    "type " + type,
    type === "docx" ? "DOC" : type.toUpperCase(),
  );
}
function renderSidebar() {
  $("count").textContent = library.length;
  $("files").replaceChildren(
    ...library.map((file) => {
      const b = button(file.name, () => view(file.id), "file");
      b.replaceChildren(badge(file), el("span", "truncate", file.name));
      return b;
    }),
  );
  $("history").replaceChildren(...chats.map(historyRow));
  if (!chats.length)
    $("history").append(el("p", "empty", "No conversations yet"));
}
function confirmDelete(message, label, action) {
  show(
    label + "?",
    el("p", "", message),
    button(
      label,
      async () => {
        if (busy) return;
        modal.close();
        await action();
        await load();
      },
      "danger",
      "trash",
    ),
  );
}
function historyRow(item) {
  const row = el("div", "row" + (item.id === chat ? " active" : ""));
  const open = button(item.title, async () => {
    if (busy) return;
    const version = ++revision;
    modal.close();
    closeNav();
    const history = await request("chats/" + item.id);
    if (version !== revision) return;
    turns = history;
    chat = item.id;
    selected = new Set(turns.at(-1).scope);
    field.value = "";
    render();
  });
  open.replaceChildren(uiIcon("chat"), el("span", "truncate", item.title));
  row.append(
    open,
    button(
      "Delete chat",
      () =>
        confirmDelete(
          "This will permanently remove this conversation.",
          "Delete chat",
          () => request("chats/" + item.id, { method: "DELETE" }),
        ),
      "icon",
      "trash",
    ),
  );
  return row;
}
$("search").onclick = () => {
  const filter = el("input"),
    rows = el("div");
  filter.type = "search";
  filter.placeholder = "Search chat titles";
  filter.oninput = () => {
    const matches = chats.filter((c) =>
      c.title.toLowerCase().includes(filter.value.toLowerCase()),
    );
    rows.replaceChildren(...matches.map(historyRow));
    if (!matches.length) rows.append(el("p", "empty", "No matching chats."));
  };
  filter.oninput();
  show("Search chats", filter, rows);
  filter.focus();
};

async function view(id, index) {
  closeNav();
  const file = await request("sources/" + id);
  const remove = button(
    "Remove source",
    () =>
      confirmDelete(
        "Removing " +
          file.name +
          " also deletes every chat that included it in the selected sources.",
        "Remove source",
        () => request("sources/" + id, { method: "DELETE" }),
      ),
    "danger",
    "trash",
  );
  const chunks = file.chunks.map(([location, text], i) => {
    const row = el("div", "passage" + (index === i ? " mark" : ""));
    row.append(el("small", "", location), el("div", "", text));
    return row;
  });
  const label = library.find((f) => f.id === id)?.sample
    ? "Fictional sample · "
    : "";
  show(
    file.name,
    el("p", "empty", label + "Extracted text"),
    ...chunks,
    remove,
  );
  chunks[index]?.scrollIntoView({ block: "center" });
}

function chooseSources() {
  if (busy) return;
  const draft = new Set(selected);
  const rows = library.map((f) => {
    const row = el("label"),
      check = el("input");
    check.type = "checkbox";
    check.checked = draft.has(f.id);
    check.onchange = () =>
      check.checked ? draft.add(f.id) : draft.delete(f.id);
    row.append(
      check,
      badge(f),
      el("span", "", f.name + (f.sample ? " · Sample" : "")),
    );
    return row;
  });
  const apply = button(
    "Apply selection",
    () => {
      selected = draft;
      modal.close();
      closeNav();
      renderSuggestions();
    },
    "action",
  );
  show(
    "Select sources",
    el("p", "", "Only checked files will be searched for your next question."),
    ...rows,
    button(
      "Upload files",
      () => {
        modal.close();
        $("input").click();
      },
      "add",
      "upload",
    ),
    apply,
  );
}
$("scope").onclick = $("picker").onclick = chooseSources;
$("upload").onclick = $("attach").onclick = () => $("input").click();
$("input").onchange = () => upload([...$("input").files]);
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => {
  e.preventDefault();
  if (!modal.open) upload([...e.dataTransfer.files]);
});

function lock(value) {
  busy = value;
  for (const id of ["new", "send", "picker", "upload", "scope", "attach"])
    $(id).disabled = value;
  field.readOnly = value;
}
async function upload(files) {
  if (busy || !files.length) return;
  lock(true);
  revision++;
  closeNav();
  const errors = [],
    added = [];
  for (const file of files) {
    notify("Indexing " + file.name + "…", true);
    const data = new FormData();
    data.append("file", file);
    try {
      if (file.size > 5 * 1024 * 1024) throw new Error("Exceeds 5 MB.");
      const item = await request("sources", { method: "POST", body: data });
      library.push(item);
      added.push(item.id);
    } catch (err) {
      errors.push(file.name + " — " + err.message);
    }
  }
  if (added.length) {
    for (const f of library) if (f.sample) selected.delete(f.id);
    added.forEach((id) => selected.add(id));
  }
  $("input").value = "";
  lock(false);
  render();
  notify(
    added.length
      ? "Indexed " + added.length + " file(s). Sample sources deselected."
      : "",
  );
  if (errors.length)
    show("Upload details", ...errors.map((message) => el("p", "", message)));
}

function renderSuggestions() {
  const active = library.filter((f) => selected.has(f.id));
  $("compare").hidden = active.length < 2;
  $("selected").textContent =
    active.length + (active.length === 1 ? " source" : " sources");
  const prompts = {
    pdf: ["aim", "What are the main study objectives?"],
    txt: ["date", "When does enrollment close?"],
    docx: ["list", "What’s required for site activation?"],
  };
  const questions = active.some((f) => !f.sample)
    ? [
        ["list", "Summarize the selected sources"],
        ["date", "What key dates are mentioned?"],
        ["aim", "What are the main objectives?"],
      ]
    : Object.entries(prompts)
        .filter(([ext]) => active.some((f) => f.name.endsWith(ext)))
        .map(([, pair]) => pair);
  $("suggestions").replaceChildren(
    ...questions.map(([symbol, question]) => {
      const card = button(
        question,
        () => {
          field.value = question;
          $("composer").requestSubmit();
        },
        "card",
      );
      const top = el("div");
      top.append(uiIcon(symbol));
      top.insertAdjacentHTML("beforeend", icon("diagonal"));
      card.prepend(top);
      return card;
    }),
  );
  $("intro").textContent = active.length
    ? "Get clear answers with citations from your sources."
    : "Upload files or select sources to start a conversation.";
}

$("compare").onclick = () => {
  if (busy) return;
  if (selected.size > 4) {
    notify("Select up to four sources to compare.");
    return;
  }
  const topic = field.value.trim();
  field.value = topic ? "Compare sources on " + topic : "Compare the selected sources";
  $("composer").requestSubmit();
};

function renderTurn(turn) {
  const user = el("div", "user", turn.question);
  const author = el("div", "author");
  const logo = el("img");
  logo.src = "/mark.svg";
  logo.alt = "";
  logo.width = 28;
  const modes = {
    extractive: "Source excerpts",
    fallback: "Using source excerpts",
    synthesis: "AI synthesis",
    pending: model ? "Checking evidence and drafting an answer…" : "Searching sources…",
    insufficient: "Limited evidence",
  };
  author.append(logo, "Folio", el("small", "", modes[turn.mode]));
  const reply = el("div", "reply");
  if (turn.mode === "insufficient")
    reply.append(
      "I couldn’t find enough evidence in the selected sources. Try a more specific question or add another document.",
    );
  const results = el("div", turn.comparison ? "comparison" : "claims");
  reply.append(results);
  for (const [i, { text, source }] of turn.items.entries()) {
    const label = i + 1 + " · " + source.name + " · " + source.location;
    const cite = button(label, () => view(source.id, source.index), "cite");
    cite.replaceChildren(uiIcon("file"), el("span", "truncate", label));
    const item = el("div", "claim");
    if (turn.comparison) item.append(el("strong", "", source.name));
    item.append(el("p", "", text), cite);
    results.append(item);
  }
  for (const name of turn.missing || []) {
    const item = el("div","claim");
    item.append(el("strong","",name),el("p","","No matching evidence found."));
    results.append(item);
  }
  if (turn.items.length)
    reply.append(
      button(
        "Copy with citations",
        async () => {
          const text = turn.items
            .map(
              ({ text, source }) =>
                text + " [" + source.name + ", " + source.location + "]",
            )
            .concat((turn.missing || []).map(name => name + " — No matching evidence found."))
            .join("\n\n");
          await navigator.clipboard.writeText(text);
          notify("Answer copied");
        },
        "icon",
        "copy",
      ),
    );
  $("conversation").append(user, author, reply);
}

function render(pending) {
  renderSidebar();
  renderSuggestions();
  document.body.classList.toggle("talk", !!(turns.length || pending));
  $("title").textContent = turns[0]?.question || pending || "New chat";
  const list = $("conversation");
  list.replaceChildren();
  turns.forEach(renderTurn);
  if (pending) renderTurn({ question: pending, mode: "pending", items: [] });
  list.scrollTop = list.scrollHeight;
}
field.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("composer").requestSubmit();
  }
};
$("composer").onsubmit = async (e) => {
  e.preventDefault();
  const question = field.value.trim();
  if (busy) return;
  if (!selected.size) return chooseSources();
  if (!question) {
    field.focus();
    return notify("Enter a question first.");
  }
  revision++;
  lock(true);
  field.value = "";
  render(question);
  try {
    const result = await request("ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, scope: [...selected], chat }),
    });
    chat = result.chat;
    turns.push(result.turn);
    chats = [
      { id: chat, title: turns[0].question.slice(0, 80) },
      ...chats.filter((c) => c.id !== chat),
    ];
  } catch (err) {
    field.value = question;
    notify(err.message);
  } finally {
    lock(false);
    render();
    field.focus();
  }
};

$("help").onclick = $("guide").onclick = () =>
  show(
    "Quick guide",
    el("b", "", "Explore the sample study"),
    el(
      "p",
      "",
      "Try a suggested question about the fictional Atlas pilot. Select a citation to inspect its source.",
    ),
    el("b", "", "Bring your own files"),
    el(
      "p",
      "",
      "Drop PDF, DOCX, Markdown or UTF-8 text files here. Each file can be up to 5 MB. Scans need OCR first. Uploading deselects the samples.",
    ),
    el("b", "", "Refine a question"),
    el(
      "p",
      "",
      "Select two to four files and click Compare for an overview, or type a topic such as enrollment dates before clicking Compare. Follow-ups can reuse up to two questions while the selection stays the same. Shift + Enter adds a line. Ctrl + K starts a chat.",
    ),
    el("b", "", "Use non-sensitive files"),
    el(
      "p",
      "",
      "This demo stores extracted text and chats in a local database. Avoid patient data. Verify each excerpt before using it.",
    ),
  );
$("status").onclick = () =>
  show(
    "Local AI",
    el("b", "", "MiniLM + keyword search"),
    el(
      "p",
      "",
      "Folio combines MiniLM and BM25 search. A second local model checks how closely each candidate matches the question.",
    ),
    el(
      "p",
      "",
      model
        ? "Local synthesis is enabled with " +
            model +
            ". If validation fails, Folio shows source excerpts."
        : "Answers show excerpts from the highest-ranked passages. A matching passage may only partially answer a question.",
    ),
  );
$("settings").onclick = () => {
  const check = el("input"),
    label = el("label");
  check.type = "checkbox";
  check.checked = !localStorage.getItem("hideSuggestions");
  check.onchange = () => {
    if (check.checked) localStorage.removeItem("hideSuggestions");
    else localStorage.setItem("hideSuggestions", "1");
    document.body.classList.toggle("hideSuggestions", !check.checked);
  };
  label.append(check, "Show suggested questions");
  show(
    "Settings",
    label,
    el("p", "", "This preference applies to this browser."),
    button("Manage selected sources", chooseSources, "add", "sliders"),
    button("View AI settings", $("status").onclick, "add", "layers"),
  );
};
document.body.classList.toggle(
  "hideSuggestions",
  !!localStorage.getItem("hideSuggestions"),
);
await load(true);
