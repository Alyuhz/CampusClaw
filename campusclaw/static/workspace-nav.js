(() => {
  const links = [...document.querySelectorAll("[data-page-link]")];
  const pages = [...document.querySelectorAll("[data-page]")];
  const prompt = document.getElementById("class-prompt");

  function updatePromptCount() {
    document.getElementById("prompt-length").textContent = `${prompt.value.length} / 2000`;
  }

  const sidebar = document.getElementById("workspace-sidebar");
  const toggle = document.getElementById("nav-toggle");
  const main = document.getElementById("workspace-main");
  const narrow = matchMedia("(max-width: 899px)");
  function closeNav(restore = true) {
    document.body.classList.remove("nav-open");
    document.getElementById("nav-backdrop").hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    main.inert = false;
    sidebar.inert = narrow.matches;
    if (restore && narrow.matches && state.user) toggle.focus();
  }
  toggle.addEventListener("click", () => {
    sidebar.inert = false;
    document.body.classList.add("nav-open");
    document.getElementById("nav-backdrop").hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    main.inert = true;
    document.getElementById("nav-close").focus();
  });
  for (const id of ["nav-close", "nav-backdrop"]) document.getElementById(id).addEventListener("click", () => closeNav());
  document.addEventListener("keydown", (event) => {
    if (!document.body.classList.contains("nav-open")) return;
    if (event.key === "Escape") { event.preventDefault(); closeNav(); }
    if (event.key === "Tab") {
      const nodes = [...sidebar.querySelectorAll("a,button")].filter((node) => node.getClientRects().length && !node.disabled);
      const first = nodes[0], last = nodes.at(-1);
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
  });
  narrow.addEventListener("change", () => closeNav(false));
  document.addEventListener("workspace:closed", () => closeNav(false));
  closeNav(false);

  function showPage() {
    if (!state.user) return;
    const teacher = state.user.role === "teacher";
    document.getElementById("notebook-nav").hidden = teacher;
    const current = new URL(location.href);
    const requested = current.searchParams.get("page");
    const selected = requested === "settings" ? "assistant" : requested;
    if (requested === "settings") {
      current.searchParams.set("page", "assistant");
      history.replaceState(null, "", current);
      if (teacher) document.getElementById("guidance-settings").open = true;
    }
    const page = ["assistant", "library", "grades", ...(teacher ? [] : ["notebook"])].includes(selected) ? selected : teacher ? "library" : "assistant";
    pages.forEach((section) => { section.hidden = section.dataset.page !== page; });
    links.forEach((link) => {
      if (link.dataset.pageLink === page) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    const label = [...links.find((link) => link.dataset.pageLink === page).childNodes].filter((node) => node.nodeType === Node.TEXT_NODE).map((node) => node.textContent.trim()).join("");
    document.title = `${label} · CampusClaw`;
    document.getElementById("workspace-location").textContent = label;
    document.body.dataset.activePage = page;
    closeNav(false);
    updatePromptCount();
    document.dispatchEvent(new CustomEvent("workspace:page", { detail: page }));
  }

  links.forEach((link) => link.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    if (link.getAttribute("aria-current") === "page") return;
    history.pushState(null, "", link.href);
    showPage();
    if (narrow.matches) toggle.focus();
    window.scrollTo(0, 0);
  }));
  prompt.addEventListener("input", updatePromptCount);
  document.addEventListener("guidance:loaded", updatePromptCount);
  document.addEventListener("workspace:opened", showPage);
  addEventListener("popstate", showPage);
})();
