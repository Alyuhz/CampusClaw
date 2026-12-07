/* Animate disclosures without changing their native semantics. */
(() => {
  const initialized = new WeakSet();
  const active = new Map();
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  function enhance(details) {
    if (initialized.has(details)) return;
    const summary = [...details.children].find((node) => node.tagName === "SUMMARY");
    if (!summary) return;
    initialized.add(details);
    const body = document.createElement("div"); body.className = "disclosure-body";
    for (const node of [...details.childNodes]) if (node !== summary) body.append(node);
    details.append(body);
    let animation = null;
    let desired = details.open;
    function settle(open) {
      active.delete(details);
      details.open = open;
      body.style.height = ""; body.style.overflow = "";
    }
    summary.addEventListener("click", (event) => {
      if (event.defaultPrevented) return;
      event.preventDefault();
      const wasAnimating = Boolean(animation);
      const start = details.open ? body.getBoundingClientRect().height : 0;
      animation?.cancel(); animation = null;
      desired = wasAnimating ? !desired : !details.open;
      if (reduced.matches) { settle(desired); return; }
      details.open = true;
      body.style.overflow = "hidden";
      const target = desired ? body.scrollHeight : 0;
      animation = body.animate(
        [{height:`${start}px`, opacity: desired ? 0.4 : 1},
         {height:`${target}px`, opacity: desired ? 1 : 0.4}],
        {duration:180, easing:"cubic-bezier(.2,.7,.2,1)", fill:"both"}
      );
      active.set(details, (open = desired) => {
        animation?.cancel(); animation = null; settle(open);
      });
      const current = animation;
      current.onfinish = () => {
        if (animation !== current) return;
        current.cancel(); animation = null; settle(desired);
      };
    });

  }
  function scan(node) {
    if (node.nodeType !== 1) return;
    if (node.matches("details")) enhance(node);
    node.querySelectorAll("details").forEach(enhance);
  }
  reduced.addEventListener("change", () => {
    if (reduced.matches) for (const finish of [...active.values()]) finish();
  });
  document.addEventListener("workspace:closed", () => {
    for (const finish of [...active.values()]) finish(false);
  });
  scan(document.body);
  new MutationObserver((changes) => {
    for (const change of changes) for (const node of change.addedNodes) scan(node);
  }).observe(document.body, {childList:true, subtree:true});
})();
