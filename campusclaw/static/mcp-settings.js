(() => {
  const root = "/api/v1/mcp";
  const labels = {success: "成功", denied: "被拒", error: "出错"};
  const message = (text) => { $("mcp-status").textContent = text; };
  let directory = [];
  let selected = [];
  let generation = 0;

  function showTools() {
    const refs = new Map(directory.map((item) => [item.ref, item.description]));
    for (const ref of selected) if (!refs.has(ref)) refs.set(ref, "当前不可用");
    $("mcp-skill-tools").replaceChildren(...Array.from(refs, ([ref, description]) => {
      const label = document.createElement("label");
      label.className = "check-label";
      label.title = description;
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = ref;
      input.checked = selected.includes(ref);
      input.addEventListener("change", () => {
        selected = Array.from(
          $("mcp-skill-tools").querySelectorAll("input:checked"), (item) => item.value
        );
      });
      label.append(input, document.createTextNode(ref));
      return label;
    }));
  }

  async function refreshRecords() {
    const session = generation;
    const {items} = await request(root + "/call-records");
    if (session !== generation) return;
    $("mcp-records").replaceChildren(...items.map((record) => {
      const row = document.createElement("li");
      row.textContent = `${record.tool_ref} · ${labels[record.status]} · 用户 ${record.actor_id} · 会话 ${record.conversation_id} · 第 ${record.round} 轮 · ${record.created_at}`;
      return row;
    }));
  }

  async function refreshServices() {
    const session = generation;
    const {items} = await request(root + "/servers");
    const results = await Promise.all(items.map(async (server) => {
      const endpoint = `${root}/servers/${server.id}`;
      const {items: tools} = await request(endpoint + "/tools");
      return {server, endpoint, tools};
    }));
    if (session !== generation) return;
    directory = results.flatMap(({server, tools}) => tools.map((tool) => ({
      ref: `${tool.name}@${server.name}`, description: tool.description,
    })));
    $("mcp-servers").replaceChildren(...results.map(({server, endpoint, tools}) => {
      const row = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = server.connected ? "断开" : "连接";
      button.addEventListener("click", async () => {
        button.disabled = true;
        try {
          await request(endpoint + (server.connected ? "/disconnect" : "/connect"), {method: "POST"});
          if (session === generation) message("");
        } catch (error) {
          if (session === generation) message(error.message);
        } finally {
          if (session === generation) await refreshServices().catch((error) => message(error.message));
          button.disabled = false;
        }
      });
      const names = tools.map((tool) => tool.name).join("、");
      row.append(document.createTextNode(
        `${server.name} · ${server.connected ? "已连接" : "未连接"} · ${server.has_token ? "令牌已配置" : "令牌未配置"} ${names} `
      ), button);
      return row;
    }));
    showTools();
  }

  $("mcp-register").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    const button = form.querySelector('button[type="submit"]');
    const session = generation;
    button.disabled = true;
    try {
      await request(root + "/servers", {method: "POST", body});
      if (session !== generation) return;
      message("");
      await refreshServices();
    } catch (error) {
      if (session === generation) message(error.message);
    } finally {
      button.disabled = false;
    }
  });
  $("mcp-refresh").addEventListener("click", () => refreshRecords().catch((error) => message(error.message)));
  document.addEventListener("mcp:chat-completed", () => {
    if (state.user?.role === "teacher") refreshRecords().catch((error) => message(error.message));
  });
  document.addEventListener("workspace:opened", () => {
    generation += 1;
    if (state.user?.role === "teacher") {
      Promise.all([refreshServices(), refreshRecords()]).catch((error) => message(error.message));
    }
  });
  document.addEventListener("workspace:closed", () => {
    generation += 1;
    directory = [];
    selected = [];
    $("mcp-servers").replaceChildren();
    $("mcp-records").replaceChildren();
    showTools();
    message("");
  });
  document.addEventListener("mcp:skill-selected", (event) => {
    selected = event.detail.filter((tool) => tool !== "knowledge_search");
    showTools();
  });
})();
