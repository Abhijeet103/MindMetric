/* Organization pages: copy-to-clipboard fields and sortable result tables. */
(() => {
  document.querySelectorAll("[data-copy-target]").forEach((button) => {
    const field = document.getElementById(button.dataset.copyTarget);
    const status = document.getElementById(`${button.dataset.copyTarget}-status`);
    if (!field) return;
    field.addEventListener("focus", () => field.select());
    button.addEventListener("click", async () => {
      let message = "Link copied.";
      try {
        await navigator.clipboard.writeText(field.value);
      } catch {
        field.select();
        message = "Select and copy the link above.";
      }
      if (status) status.textContent = message;
    });
  });

  document.querySelectorAll("table[data-sortable]").forEach((table) => {
    const body = table.tBodies[0];
    const headers = [...table.tHead.rows[0].cells];
    if (body.rows.length < 2) return;
    headers.forEach((header, column) => {
      if (!header.dataset.sort) return;
      const numeric = header.dataset.sort === "number";
      const button = document.createElement("button");
      button.type = "button";
      button.className = "business-sort";
      button.textContent = header.textContent;
      header.replaceChildren(button);
      button.addEventListener("click", () => {
        // Scores and flags are most useful highest first; names start at A.
        const initial = numeric ? "descending" : "ascending";
        const previous = header.getAttribute("aria-sort");
        const direction = previous ? (previous === "ascending" ? "descending" : "ascending") : initial;
        headers.forEach((other) => other.removeAttribute("aria-sort"));
        header.setAttribute("aria-sort", direction);
        const sign = direction === "ascending" ? 1 : -1;
        const value = (row) => row.cells[column].dataset.value ?? row.cells[column].textContent.trim();
        const rows = [...body.rows].sort((a, b) => {
          const left = value(a);
          const right = value(b);
          // Rows without a score yet stay at the bottom in either direction.
          if (left === "" || right === "") return (left === "") - (right === "");
          return sign * (numeric ? Number(left) - Number(right) : left.localeCompare(right));
        });
        body.append(...rows);
      });
    });
  });
})();
