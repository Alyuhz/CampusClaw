(() => {
  const chat = { id: null, stream: null, prompt: null, skills: [], chats: [], offset: 0,
    messages: [], historyOffset: 0, navigation: 0, login: 0 };
  const paths = { skills: "/api/v1/skills", prompt: "/api/v1/prompt", chats: "/api/v1/conversations" };
  const status = (value) => { $("conversation-status").textContent = value; };
  const configStatus = (value) => { $("guidance-status").textContent = value; };
  const conversationPath = (id) => paths.chats + "/" + id;
  const option = (value, label) => new Option(label, String(value));
  let renameEdit = null;

  function controls() {
    const blocked = !chat.id || Boolean(chat.stream);
    $("conversation-question").disabled = blocked;
    $("conversation-send").disabled = blocked;
    $("conversation-stop").disabled = !chat.stream;
    $("conversation-delete").disabled = blocked;
  }

  function showSkill() {
    const item = chat.skills.find((skill) => String(skill.id) === $("skill-edit").value);
    $("skill-name").value = item?.name || "";
    $("skill-description").value = item?.description || "";
    $("skill-terms").value = item?.trigger_terms || "";
    $("skill-instructions").value = item?.instructions || "";
    $("skill-enabled").checked = item?.enabled ?? true;
    document.dispatchEvent(new CustomEvent("mcp:skill-selected", { detail: item?.tools || [] }));
  }

  async function loadSkills(session = chat.login) {
    const { items } = await request(paths.skills);
    if (session !== chat.login) return;
    chat.skills = items;
    const selected = $("conversation-skill").value;
    const editable = $("skill-edit").value;
    const available = items.filter((item) => item.enabled);
    $("conversation-skill").replaceChildren(...available.map((item) => option(item.id, item.name)));
    if (available.some((item) => String(item.id) === selected)) $("conversation-skill").value = selected;
    $("conversation-new").querySelector('button[type="submit"]').disabled = !available.length;
    $("skill-edit").replaceChildren(option("", "新建技能"), ...items.map((i) => option(i.id, i.name)));
    if (items.some((item) => String(item.id) === editable)) $("skill-edit").value = editable;
    showSkill();
  }

  async function loadList(append = false) {
    const session = chat.login;
    const offset = append ? chat.offset : 0;
    const { items } = await request(paths.chats + "?offset=" + offset);
    if (session !== chat.login) return;
    const all = append ? [...chat.chats, ...items] : items;
    chat.chats = [...new Map(all.map((item) => [item.id, item])).values()];
    chat.offset = offset + items.length;
    renderList();
    $("conversation-older").classList.toggle("hidden", items.length < 20);
  }

  function renderList() {
    const list = $("conversation-list");
    list.replaceChildren(...chat.chats.map((item) => {
      const button = document.createElement("button");
      button.type = "button"; button.className = "conversation-item";
      button.textContent = item.title; button.dataset.id = item.id;
      if (item.id === chat.id) button.setAttribute("aria-current", "true");
      button.addEventListener("click", () => select(item.id));
      const row = document.createElement("div"); row.className = "conversation-row";
      const edit = document.createElement("button"); edit.type = "button";
      edit.className = "rename-button"; edit.textContent = "✎";
      edit.setAttribute("aria-label", "重命名会话：" + item.title);
      edit.addEventListener("click", () => beginRename(item));
      row.append(button, edit);
      return row;
    }));
    if (!chat.chats.length) list.textContent = "还没有会话，开始一个新问题吧。";
  }
  function beginRename(item) {
    renameEdit = {id: item.id, title: item.title, session: chat.login};
    $("conversation-rename-form").hidden = false;
    $("conversation-title").value = item.title;
    $("conversation-rename-status").textContent = "最多80个字符，Enter保存，Escape取消。";
    $("conversation-rename-save").disabled = false;
    $("conversation-title").focus(); $("conversation-title").select();
  }
  function closeRename(restore = false) {
    const id = renameEdit?.id; renameEdit = null;
    $("conversation-rename-form").hidden = true;
    $("conversation-title").value = "";
    $("conversation-rename-status").textContent = "";
    if (restore) $("conversation-list").querySelector(`[data-id="${id}"]`)?.focus();
  }
  $("conversation-rename-cancel").addEventListener("click", () => closeRename(true));
  $("conversation-rename-form").addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.preventDefault(); closeRename(true); }
  });
  $("conversation-rename-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const edit = renameEdit;
    if (!edit || $("conversation-rename-save").disabled) return;
    const title = $("conversation-title").value.trim();
    if (!title) { $("conversation-rename-status").textContent = "会话名称不能为空。"; return; }
    $("conversation-rename-save").disabled = true;
    $("conversation-rename-status").textContent = "正在保存…";
    try {
      const saved = await request(conversationPath(edit.id), {method: "PATCH",
        body: {title, expected_title: edit.title}});
      if (edit.session !== chat.login) return;
      chat.chats = chat.chats.map((item) => item.id === saved.id ? {...item, ...saved} : item);
      renderList();
      if (renameEdit === edit) { closeRename(true); status("会话名称已更新"); }
    } catch (error) {
      if (renameEdit === edit && edit.session === chat.login) $("conversation-rename-status").textContent = error.message;
    } finally {
      if (renameEdit === edit && edit.session === chat.login) $("conversation-rename-save").disabled = false;
    }
  });
  document.addEventListener("workspace:page", () => closeRename());
  const scroller = $("chat-scroll");
  const nearBottom = () => scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 90;

  function addMessage(item, parent = $("conversation-history")) {
    const article = document.createElement("article");
    article.className = "chat-message";
    article.dataset.role = item.role;
    const title = document.createElement("strong");
    title.textContent = item.role === "assistant" ? "解题助手" : "你";
    const text = document.createElement("p");
    text.textContent = item.content;
    const state = document.createElement("small");
    const states = { streaming: "生成中", interrupted: "已停止", failed: "生成失败" };
    state.textContent = [states[item.status], item.degraded ? "本地引导模式" : ""].filter(Boolean).join(" · ");
    const refs = document.createElement("div");
    addReferences(refs, item.citations || []);
    article.append(title, text, state, refs);
    parent.append(article);
    return { text, state, refs };
  }

  function addReferences(target, items) {
    target.replaceChildren(...items.map((item, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "ghost";
      button.textContent = `[${index + 1}] ${item.title} · 第 ${item.start_line}–${item.end_line} 行`;
      button.addEventListener("click", () => {
        const detail = document.createElement("small");
        detail.textContent = item.snippet || "可在本班资料中按行号核对来源。";
        button.replaceWith(detail);
      });
      return button;
    }));
  }

  async function showHistory(append = false) {
    if (!chat.id) return;
    const navigation = chat.navigation;
    const offset = append ? chat.historyOffset : 0;
    const data = await request(conversationPath(chat.id) + "?offset=" + offset);
    if (navigation !== chat.navigation || chat.stream) return;
    const all = append ? [...data.messages, ...chat.messages] : data.messages;
    chat.messages = [...new Map(all.map((item) => [item.id, item])).values()];
    chat.historyOffset = offset + data.messages.length;
    const follow = !append && nearBottom();
    const oldHeight = scroller.scrollHeight;
    const oldTop = scroller.scrollTop;
    $("conversation-history").replaceChildren();
    chat.messages.forEach((item) => addMessage(item));
    $("history-older").classList.toggle("hidden", data.messages.length < 20);
    if (append) scroller.scrollTop = oldTop + scroller.scrollHeight - oldHeight;
    else if (follow) scroller.scrollTop = scroller.scrollHeight;
  }

  async function select(id) {
    closeRename();
    chat.stream?.abort();
    chat.stream = null;
    chat.id = id || null;
    renderList();
    $("chat-welcome").hidden = Boolean(id);
    chat.navigation += 1;
    const navigation = chat.navigation;
    controls();
    $("conversation-question").value = "";
    $("conversation-history").replaceChildren();
    $("history-older").classList.add("hidden");
    status(id ? "正在载入会话…" : "请先新建或选择会话");
    if (id) {
      try {
        await showHistory();
        if (navigation === chat.navigation) status(chat.messages.length ? "" : "还没有消息，可以提问。");
      } catch (error) {
        if (navigation === chat.navigation) status(error.message);
      }
    }
  }

  async function consume(response, onEvent) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8", { fatal: true });
    let buffer = "";
    let sequence = 0;
    let terminal = false;
    try {
      while (true) {
        const { done, value } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) !== -1) {
          if (boundary > 65536) throw new Error("回复事件超出大小限制");
          const frame = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          if (frame.startsWith(":")) continue;
          const lines = frame.split("\n");
          const event = lines.find((line) => line.startsWith("event: "))?.slice(7);
          const data = lines.find((line) => line.startsWith("data: "))?.slice(6);
          const id = Number(lines.find((line) => line.startsWith("id: "))?.slice(4));
          if (!event || !data || id !== ++sequence || terminal) throw new Error("回复事件顺序无效");
          terminal = event === "done" || event === "error";
          onEvent(event, JSON.parse(data));
        }
        if (buffer.length > 65536) throw new Error("回复事件超出大小限制");
        if (done) break;
      }
      if (!terminal || buffer.trim()) throw new Error("连接提前结束，请刷新会话查看状态");
    } finally {
      await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
  }

  $("conversation-message").addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = $("conversation-question").value.trim();
    if (!chat.id || chat.stream || question.length < 2) return;
    const abort = new AbortController();
    chat.stream = abort;
    controls();
    const conversation = chat.id;
    const headers = { Authorization: "Bearer " + state.token };
    const user = addMessage({ role: "user", content: question });
    const assistant = addMessage({ role: "assistant", content: "", status: "streaming" });
    scroller.scrollTop = scroller.scrollHeight;
    let started = false;
    let toolStatus = "";
    status("正在检索本班资料…");
    try {
      const csrf = await fetch("/api/v1/auth/csrf", { headers, signal: abort.signal });
      if (!csrf.ok) throw new Error((await csrf.json()).message);
      const body = { content: question, client_message_id: crypto.randomUUID() };
      const response = await fetch(conversationPath(conversation) + "/messages", {
        method: "POST", credentials: "same-origin", signal: abort.signal, body: JSON.stringify(body),
        headers: { ...headers, "X-CSRF-Token": (await csrf.json()).data.csrf_token,
          "Content-Type": "application/json", Accept: "text/event-stream" },
      });
      if (!response.ok) throw new Error((await response.json()).message);
      started = true;
      $("conversation-question").value = "";
      await consume(response, (kind, data) => {
        if (chat.stream !== abort) return;
        if (kind === "meta") {
          if (data.tools?.length) {
            toolStatus = " · " + data.tools.map(({tool, status}) =>
              `${tool} ${{success: "成功", denied: "被拒", error: "出错"}[status] || status}`
            ).join("，");
          }
          assistant.state.textContent = (data.degraded ? "本地引导模式 · 生成中" : "生成中") + toolStatus;
        } else if (kind === "citations") {
          addReferences(assistant.refs, data.items);
        } else if (kind === "delta") {
          const follow = nearBottom();
          assistant.text.append(document.createTextNode(data.text));
          if (follow) scroller.scrollTop = scroller.scrollHeight;
        } else if (kind === "done") {
          assistant.state.textContent = "已完成" + toolStatus;
          document.dispatchEvent(new Event("mcp:chat-completed"));
          status("");
        } else if (kind === "error") {
          assistant.state.textContent = data.status === "interrupted" ? "已停止" : "生成失败";
          status(data.message);
        }
      });
    } catch (error) {
      if (chat.stream !== abort) return;
      if (!started) {
        user.text.parentElement.remove();
        assistant.text.parentElement.remove();
      }
      assistant.state.textContent = abort.signal.aborted ? "已停止" : "回复未完成";
      status(abort.signal.aborted ? "已停止显示，可刷新会话查看保存状态。" : error.message);
    } finally {
      if (chat.stream === abort) {
        chat.stream = null;
        controls();
        if (!abort.signal.aborted) await showHistory().catch(() => {});
      }
    }
  });

  $("conversation-stop").addEventListener("click", () => chat.stream?.abort());
  $("conversation-older").addEventListener("click", () => loadList(true).catch((error) => status(error.message)));
  $("history-older").addEventListener("click", () => showHistory(true).catch((error) => status(error.message)));
  $("conversation-new").addEventListener("submit", async (event) => {
    event.preventDefault();
    const session = chat.login;
    const button = event.submitter;
    button.disabled = true;
    try {
      const item = await request(paths.chats, { method: "POST",
        body: { skill_id: Number($("conversation-skill").value) } });
      if (session !== chat.login) return;
      await loadList();
      if (session !== chat.login) return;
      await select(item.id);
    } catch (error) {
      if (session === chat.login) status(error.message);
    } finally {
      if (session === chat.login) button.disabled = false;
    }
  });

  $("conversation-delete").addEventListener("click", async () => {
    const id = chat.id;
    if (!id || chat.stream || !window.confirm("删除这段会话和其中的消息？")) return;
    const session = chat.login;
    $("conversation-delete").disabled = true;
    try {
      await request(conversationPath(id), { method: "DELETE" });
      if (session !== chat.login) return;
      if (chat.id === id) await select(null);
      await loadList();
    } catch (error) {
      if (session === chat.login) status(error.message);
    } finally {
      if (session === chat.login) controls();
    }
  });
  document.addEventListener("learning:open-chat", async (event) => {
    const session = chat.login;
    try {
      await loadList();
      if (session !== chat.login) return;
      await select(event.detail);
      $("conversation-question").focus();
    } catch (error) { if (session === chat.login) status(error.message); }
  });
  $("skill-edit").addEventListener("change", showSkill);
  $("prompt-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!chat.prompt || $("prompt-fields").disabled) return;
    const session = chat.login;
    $("prompt-fields").disabled = true;
    try {
      const saved = await request(paths.prompt, { method: "PUT",
        body: { expected_version: chat.prompt.version, body: $("class-prompt").value } });
      if (session !== chat.login) return;
      chat.prompt = saved;
      configStatus("提示词已保存 · 版本 " + chat.prompt.version);
    } catch (error) {
      if (session === chat.login) configStatus(error.message);
    } finally {
      if (session === chat.login) $("prompt-fields").disabled = false;
    }
  });

  $("skill-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if ($("skill-fields").disabled) return;
    const session = chat.login;
    const item = chat.skills.find((skill) => String(skill.id) === $("skill-edit").value);
    const body = { name: $("skill-name").value, description: $("skill-description").value,
      trigger_terms: $("skill-terms").value, instructions: $("skill-instructions").value,
      enabled: $("skill-enabled").checked,
      tools: ["knowledge_search", ...Array.from(
        $("mcp-skill-tools").querySelectorAll("input:checked"), (input) => input.value
      )] };
    if (item) body.expected_version = item.version;
    $("skill-fields").disabled = true;
    try {
      const saved = await request(item ? paths.skills + "/" + item.id : paths.skills,
        { method: item ? "PUT" : "POST", body });
      if (session !== chat.login) return;
      await loadSkills(session);
      if (session !== chat.login) return;
      $("skill-edit").value = String(saved.id);
      showSkill();
      configStatus("技能已保存 · 版本 " + saved.version);
    } catch (error) {
      if (session === chat.login) configStatus(error.message);
    } finally {
      if (session === chat.login) $("skill-fields").disabled = false;
    }
  });

  document.addEventListener("workspace:opened", async () => {
    const session = ++chat.login;
    const teacher = state.user.role === "teacher";
    $("guidance-settings").classList.toggle("hidden", !teacher);
    await select(null);
    loadList().catch((error) => { if (session === chat.login) status(error.message); });
    const skills = loadSkills(session);
    if (teacher) {
      configStatus("正在载入配置…");
      try {
        const [prompt] = await Promise.all([request(paths.prompt), skills]);
        if (session !== chat.login) return;
        chat.prompt = prompt;
        $("class-prompt").value = prompt.body;
        document.dispatchEvent(new Event("guidance:loaded"));
        $("prompt-fields").disabled = false;
        $("skill-fields").disabled = false;
        configStatus("");
      } catch (error) {
        if (session === chat.login) configStatus(error.message);
      }
    } else {
      skills.catch((error) => { if (session === chat.login) status(error.message); });
    }
  });
  document.addEventListener("workspace:closed", () => {
    chat.login += 1;
    chat.prompt = null;
    $("prompt-fields").disabled = true;
    $("skill-fields").disabled = true;
    $("guidance-settings").open = false;
    chat.skills = [];
    chat.chats = [];
    chat.messages = [];
    $("class-prompt").value = "";
    $("skill-edit").replaceChildren();
    $("conversation-list").replaceChildren();
    $("conversation-skill").replaceChildren();
    showSkill();
    select(null);
  });
})();
