(() => {
  const links = [...document.querySelectorAll("[data-page-link]")];
  const pages = [...document.querySelectorAll("[data-page]")];
  const prompt = document.getElementById("class-prompt");

  function updatePromptCount() {
    document.getElementById("prompt-length").textContent = `${prompt.value.length} / 2000`;
  }

  function showPage() {
    if (!state.user) return;
    const teacher = state.user.role === "teacher";
    const current = new URL(location.href);
    const requested = current.searchParams.get("page");
    const selected = requested === "settings" ? "assistant" : requested;
    if (requested === "settings") {
      current.searchParams.set("page", "assistant");
      history.replaceState(null, "", current);
      if (teacher) document.getElementById("guidance-settings").open = true;
    }
    const page = ["assistant", "library", "grades"].includes(selected) ? selected : teacher ? "library" : "assistant";
    pages.forEach((section) => { section.hidden = section.dataset.page !== page; });
    links.forEach((link) => {
      if (link.dataset.pageLink === page) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    document.title = `${links.find((link) => link.dataset.pageLink === page).textContent} · CampusClaw`;
    updatePromptCount();
    document.dispatchEvent(new CustomEvent("workspace:page", { detail: page }));
  }

  links.forEach((link) => link.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    if (link.getAttribute("aria-current") === "page") return;
    history.pushState(null, "", link.href);
    showPage();
    window.scrollTo(0, 0);
  }));
  prompt.addEventListener("input", updatePromptCount);
  document.addEventListener("guidance:loaded", updatePromptCount);
  document.addEventListener("workspace:opened", showPage);
  addEventListener("popstate", showPage);
})();
