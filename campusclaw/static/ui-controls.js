/* Shared, dependency-free select presentation. Native fields remain the data source. */
(() => {
  const components = new Map();
  let opened = null;
  let serial = 0;
  const labelOf = (select) => select.getAttribute("aria-label") || [...(select.labels || [])]
    .map((label) => [...label.childNodes].filter((node) => node.nodeType === Node.TEXT_NODE)
      .map((node) => node.textContent.trim()).join(" ")).join(" ") || "选择选项";

  function close(restore = false) {
    if (!opened) return;
    const old = opened;
    opened = null;
    old.panel.hidden = true;
    old.trigger.setAttribute("aria-expanded", "false");
    old.trigger.removeAttribute("aria-activedescendant");
    if (restore && old.trigger.isConnected && !old.trigger.disabled) old.trigger.focus();
  }

  function enhance(select) {
    if (components.has(select) || select.multiple || select.size > 1) return;
    const wrapper = document.createElement("span");
    wrapper.className = "select-control";
    select.before(wrapper); wrapper.append(select);
    select.classList.add("select-source");
    select.tabIndex = -1; select.setAttribute("aria-hidden", "true");
    const trigger = document.createElement("button");
    trigger.type = "button"; trigger.className = "select-trigger";
    trigger.setAttribute("role", "combobox");
    trigger.setAttribute("aria-haspopup", "listbox"); trigger.setAttribute("aria-expanded", "false");
    const value = document.createElement("span"); value.className = "select-value";
    const caret = document.createElement("span"); caret.className = "select-caret"; caret.setAttribute("aria-hidden", "true");
    trigger.append(value, caret); wrapper.append(trigger);
    const error = document.createElement("small"); error.className = "field-error"; error.id = `select-error-${++serial}`; error.hidden = true; wrapper.append(error);
    const panel = document.createElement("div"); panel.id = `select-options-${serial}`; panel.className = "select-menu";
    panel.setAttribute("role", "listbox"); panel.hidden = true; document.body.append(panel);
    trigger.setAttribute("aria-controls", panel.id);
    const item = { select, wrapper, trigger, panel, value, error, active: -1, typed: "", typedAt: 0 };
    components.set(select, item);
    const options = () => [...select.options];
    const enabled = () => options().map((o, i) => !o.disabled && !o.parentElement.disabled && !o.hidden ? i : -1).filter((i) => i >= 0);

    function refresh() {
      const name = labelOf(select);
      const text = select.selectedOptions[0]?.textContent || "暂无可选项";
      value.textContent = text;
      trigger.setAttribute("aria-label", `${name}：${text}`);
      panel.setAttribute("aria-label", name);
      trigger.disabled = select.matches(":disabled") || !options().length;
      trigger.setAttribute("aria-required", String(select.required));
      wrapper.classList.toggle("is-disabled", trigger.disabled);
      if (opened === item) { if (trigger.disabled) close(); else render(); }
    }
    function position() {
      const box = trigger.getBoundingClientRect();
      const width = Math.min(Math.max(box.width, 180), innerWidth - 24);
      const below = innerHeight - box.bottom - 12;
      const above = box.top - 12;
      const up = below < 180 && above > below;
      panel.style.width = `${width}px`;
      panel.style.maxHeight = `${Math.max(40, Math.min(280, up ? above : below))}px`;
      panel.style.left = `${Math.max(12, Math.min(box.left, innerWidth - width - 12))}px`;
      panel.style.top = up ? "auto" : `${Math.max(12, box.bottom + 6)}px`;
      panel.style.bottom = up ? `${Math.max(12, innerHeight - box.top + 6)}px` : "auto";
    }
    function render() {
      panel.replaceChildren(...options().map((option, index) => {
        const row = document.createElement("div");
        row.id = `${panel.id}-${index}`; row.className = "select-option";
        row.setAttribute("role", "option"); row.setAttribute("aria-selected", String(option.selected));
        const disabled = option.disabled || option.parentElement.disabled;
        row.setAttribute("aria-disabled", String(Boolean(disabled)));
        row.hidden = option.hidden;
        row.classList.toggle("is-active", index === item.active);
        const mark = document.createElement("span"); mark.className = "option-check"; mark.textContent = option.selected ? "✓" : ""; mark.setAttribute("aria-hidden", "true");
        const text = document.createElement("span"); text.textContent = option.textContent;
        row.append(text, mark);
        row.addEventListener("pointerdown", (event) => event.preventDefault());
        row.addEventListener("click", () => { if (!disabled) choose(index); });
        return row;
      }));
      if (item.active >= 0 && options()[item.active]) trigger.setAttribute("aria-activedescendant", `${panel.id}-${item.active}`);
      else trigger.removeAttribute("aria-activedescendant");
      position();
    }
    function focusOption(index) {
      item.active = index;
      render();
      if (panel.children[index]) panel.scrollTop = Math.max(0, panel.children[index].offsetTop - panel.clientHeight / 2);
    }
    function open() {
      refresh(); if (trigger.disabled) return;
      close(); opened = item; panel.hidden = false;
      trigger.setAttribute("aria-expanded", "true");
      item.active = enabled().includes(select.selectedIndex) ? select.selectedIndex : (enabled()[0] ?? -1);
      render();
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) panel.animate(
        [{opacity:0, transform:"translateY(-4px)"}, {opacity:1, transform:"translateY(0)"}],
        {duration:140, easing:"ease-out"}
      );
      if (panel.children[item.active]) panel.scrollTop = Math.max(0, panel.children[item.active].offsetTop - panel.clientHeight / 2);
    }
    function choose(index) {
      if (!enabled().includes(index)) return;
      const changed = select.selectedIndex !== index;
      select.selectedIndex = index; error.hidden = true; trigger.removeAttribute("aria-invalid");
      close(true); refresh();
      if (changed) { select.dispatchEvent(new Event("input", {bubbles:true})); select.dispatchEvent(new Event("change", {bubbles:true})); }
    }
    trigger.addEventListener("click", (event) => { event.preventDefault(); opened === item ? close() : open(); });
    trigger.addEventListener("focus", refresh);
    trigger.addEventListener("blur", () => { if (opened === item) close(); });
    trigger.addEventListener("keydown", (event) => {
      const keys = ["ArrowDown", "ArrowUp", "Home", "End", "Enter", " ", "Escape"];
      if (event.key === "Tab") { close(); return; }
      if (event.key === "Escape") { if (opened === item) { event.preventDefault(); event.stopPropagation(); close(true); } return; }
      if (keys.includes(event.key)) {
        event.preventDefault();
        if (opened !== item) { open(); if (["Enter", " "].includes(event.key)) return; }
        const choices = enabled(); if (!choices.length) return;
        const current = Math.max(0, choices.indexOf(item.active));
        if (event.key === "Enter" || event.key === " ") choose(item.active);
        else if (event.key === "Home") focusOption(choices[0]);
        else if (event.key === "End") focusOption(choices.at(-1));
        else focusOption(choices[Math.max(0, Math.min(choices.length - 1, current + (event.key === "ArrowDown" ? 1 : -1)))]);
      } else if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault(); if (opened !== item) open();
        const now = Date.now(); item.typed = (now - item.typedAt < 800 ? item.typed : "") + event.key.toLocaleLowerCase(); item.typedAt = now;
        const match = enabled().find((index) => options()[index].textContent.trim().toLocaleLowerCase().startsWith(item.typed));
        if (match !== undefined) focusOption(match);
      }
    });
    select.addEventListener("change", refresh);
    select.addEventListener("focus", () => trigger.focus());
    select.addEventListener("invalid", (event) => {
      event.preventDefault(); refresh();
      error.textContent = "请选择" + labelOf(select); error.hidden = false;
      trigger.setAttribute("aria-invalid", "true"); trigger.setAttribute("aria-describedby", error.id); trigger.focus();
    });
    item.refresh = refresh; item.position = position; refresh();
  }
  function scan() {
    document.querySelectorAll("select").forEach(enhance);
    for (const [select, item] of components) {
      if (!select.isConnected) { if (opened === item) close(); item.panel.remove(); components.delete(select); }
      else item.refresh();
    }
  }
  // Only data-source changes are observed; generated controls never trigger another scan.
  const observer = new MutationObserver((changes) => {
    if (changes.some((change) => (change.type === "attributes" ? (change.target.matches("fieldset") || Boolean(change.target.closest("select"))) : change.target.closest?.("select")) ||
      [...change.addedNodes, ...change.removedNodes].some((node) => node.nodeType === 1 && (node.matches("select,fieldset") || node.querySelector("select"))))) scan();
  });
  observer.observe(document.body, {subtree:true, childList:true, attributes:true, attributeFilter:["disabled", "required", "label", "selected", "hidden"]});
  document.addEventListener("pointerdown", (event) => { if (opened && !opened.wrapper.contains(event.target) && !opened.panel.contains(event.target)) close(); });
  for (const event of ["workspace:page", "workspace:closed"]) document.addEventListener(event, () => close());
  addEventListener("resize", () => close());
  addEventListener("scroll", (event) => { if (opened && !opened.panel.contains(event.target)) opened.position(); }, true);
  document.addEventListener("reset", () => queueMicrotask(scan));
  scan();
})();
