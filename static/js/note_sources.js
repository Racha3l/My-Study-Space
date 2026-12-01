// ------------------------------------------------------------------
// note_sources.js: the "📚 Taken from" line under a note's title (LG4).
// Shows the resources the note was written from, each a link (opening in a
// new tab) with × to unlink it, and "+ Add a source" to link one by hand.
// note_editor.js also tells us (a "note-sources" event) when writing in the
// Learning ground has just linked a new one.
// ------------------------------------------------------------------

(function () {
  const data = JSON.parse(document.getElementById("note-sources-data").textContent);
  const list = document.getElementById("sources-list");
  const none = document.getElementById("sources-none");
  const chooser = document.getElementById("source-chooser");
  const openButton = document.getElementById("source-add-open");
  const select = document.getElementById("source-select");
  const errorText = document.getElementById("sources-error");

  // Draw the sources. Built with textContent (never as HTML), so a title
  // can't break the page.
  function draw(sources) {
    list.textContent = "";
    sources.forEach(function (source) {
      const chip = document.createElement("span");
      chip.className = "chip source-chip";
      const link = document.createElement("a");
      link.href = source.url;
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = `${source.icon} ${source.title}`;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "source-remove";
      remove.textContent = "×";
      remove.title = "Unlink (the resource itself stays)";
      remove.setAttribute("aria-label", `Unlink ${source.title}`);
      remove.addEventListener("click", () => send(data.remove_url.replace("999999999", source.id), {}));
      chip.append(link, remove);
      list.append(chip);
    });
    none.hidden = sources.length > 0;
  }

  // Send a change to app.py; it replies with the sources as they are now
  async function send(url, body) {
    errorText.textContent = "";
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const reply = await response.json();
      if (!response.ok) throw new Error(reply.error || "That didn't work.");
      draw(reply.sources);
      return true;
    } catch (problem) {
      errorText.textContent = problem.message;
      return false;
    }
  }

  // "+ Add a source" shows the chooser; Cancel hides it again
  function showChooser(open) {
    chooser.hidden = !open;
    openButton.hidden = open;
    if (open) select.focus();
  }
  openButton.addEventListener("click", () => showChooser(true));
  document.getElementById("source-cancel").addEventListener("click", () => showChooser(false));
  document.getElementById("source-add").addEventListener("click", async function () {
    if (!select.value) {
      errorText.textContent = "Choose a resource first.";
      return;
    }
    if (await send(data.add_url, { resource_id: Number(select.value) })) {
      select.value = "";
      showChooser(false);
    }
  });

  // Writing in the Learning ground linked a new source (from note_editor.js)
  document.addEventListener("note-sources", (event) => draw(event.detail));

  draw(data.sources);
})();
