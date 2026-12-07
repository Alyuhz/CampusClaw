(() => {
  const api = "/api/v1/learning";
  const subjects = ["语文", "数学", "英语", "物理", "化学", "生物", "历史", "政治", "地理"];
  const statusLabels = {generating: "生成中", completed: "已生成", failed: "生成失败", invalidated: "来源已删除"};
  const option = (value, label) => new Option(label, String(value));
  const form = $("note-form");
  let session = 0;
  let selection = {term: "", subject: ""};
  let adviceRevision = 0;
  let adviceId = null;
  let adviceRequest = null;
  let notesRevision = 0;
  let selectedNote = null;
  let selectedPractice = null;
  let practiceRequest = null;
  let feedbackRequest = null;
  let notesOffset = 0;
  let activeStudent = false;

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  function button(label, action) {
    const node = element("button", label, "ghost");
    node.type = "button";
    node.addEventListener("click", action);
    return node;
  }
  function message(id, text) { $(id).textContent = text; }
  const student = () => state.user?.role === "student";
  const uuid = () => crypto.randomUUID();

  async function waitForResult(resource, value, stillCurrent) {
    const deadline = Date.now() + 26000;
    while (value.status === "generating" && stillCurrent() && Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      if (!stillCurrent()) return null;
      value = await request(api + resource + value.id);
    }
    if (!stillCurrent()) return null;
    if (value.status === "generating") throw new Error("仍在生成，可稍后重新检查。");
    if (value.status !== "completed") throw new Error("生成未完成，请重新发起。");
    return value;
  }

  function resetAdvice() {
    adviceRevision++;
    adviceId = null;
    adviceRequest = null;
    $("advice-content").replaceChildren();
    $("advice-chat").hidden = true;
    $("advice-history-list").replaceChildren();
    message("advice-status", selection.term ? "选择当前学期，生成有成绩依据的七天学习安排。" : "当前没有可用成绩，请先由教师导入并绑定你的成绩。");
    $("advice-generate").disabled = !selection.term || !student();
  }

  function showAdvice(data) {
    adviceId = data.id;
    const content = $("advice-content");
    content.replaceChildren();
    if (data.status !== "completed") {
      message("advice-status", statusLabels[data.status] || "建议不可用");
      $("advice-chat").hidden = true;
      return;
    }
    message("advice-status", data.stale ? "数据已更新，可重新生成。以下为原建议快照。" : "AI 学习计划已生成");
    content.append(element("h3", "成绩变化"));
    const list = element("ul");
    for (const course of data.evidence.courses) {
      const change = course.change === null ? "只有一次成绩，无法判断趋势"
        : `最近变化 ${course.change > 0 ? "+" : ""}${course.change} 分`;
      list.append(element("li", `${course.subject} · 得分率 ${course.latest_percent}% · ${change}${course.declining ? " · 连续两次下降" : ""}`));
    }
    content.append(list, element("h3", "优先学习科目"));
    content.append(element("p", data.evidence.priorities.join("、") + "。按最新得分率和近期变化排序。"));
    const evidence = element("details");
    evidence.append(element("summary", "展开考试与错题依据"));
    for (const course of data.evidence.courses) {
      for (const point of course.points) {
        evidence.append(element("p", `${point.id} · ${point.title} · ${course.subject} ${point.score}/${point.maximum}`));
      }
    }
    for (const note of data.evidence.notes) {
      evidence.append(element("p", `错题 #${note.id} · ${note.subject} · ${note.question} · 标签 ${note.tags.join("、") || "未设置"}`));
    }
    content.append(evidence, element("h3", "七天学习计划"));
    const days = element("div", undefined, "learning-plan");
    for (const day of data.content.days) {
      const card = element("article", undefined, "learning-day");
      card.append(element("h3", `第 ${day.day} 天`));
      for (const item of day.items) {
        card.append(element("p", `${item.subject} · ${item.minutes} 分钟`));
        card.append(element("p", data.activities[item.activity]));
        if (item.topics.length) card.append(element("p",
          item.topics.map((topic) => `${topic.tag}（错题 #${topic.note_id}）`).join("、")));
        card.append(element("small", "依据 " + item.exam_refs.join("、")));
      }
      days.append(card);
    }
    content.append(days);
    $("advice-chat").hidden = false;
  }

  document.addEventListener("grades:selection", (event) => {
    selection = event.detail;
    $("learning-advice").hidden = !student();
    resetAdvice();
  });
  $("advice-generate").addEventListener("click", async () => {
    if (!student() || !selection.term) return;
    const current = adviceRevision;
    const login = session;
    const [year, semester] = selection.term.split("-").map(Number);
    adviceRequest ??= uuid();
    const body = {year, semester, request_id: adviceRequest};
    if (selection.subject) body.subject = selection.subject;
    $("advice-generate").disabled = true;
    $("advice-chat").hidden = true;
    $("advice-content").replaceChildren();
    message("advice-status", "AI 正在生成建议…");
    try {
      let data = await request(api + "/advice", {method: "POST", body});
      data = await waitForResult("/advice/", data, () => current === adviceRevision && login === session);
      if (!data || current !== adviceRevision || login !== session) return;
      showAdvice(data);
      adviceRequest = null;
    } catch (error) {
      if (current === adviceRevision && login === session) {
        message("advice-status", error.message);
        adviceRequest = null;
      }
    } finally {
      if (current === adviceRevision && login === session) $("advice-generate").disabled = false;
    }
  });
  $("advice-history").addEventListener("click", async () => {
    const revision = adviceRevision;
    const login = session;
    try {
      const {items} = await request(api + "/advice");
      if (revision !== adviceRevision || login !== session) return;
      $("advice-history-list").replaceChildren(...items.map((item) => {
        const li = element("li");
        li.append(button(`${item.scope.year} 年第 ${item.scope.semester} 学期 · ${item.scope.subject || "全科"} · ${statusLabels[item.status]}`,
          async () => {
            try {
              const advice = await request(api + "/advice/" + item.id);
              if (revision === adviceRevision && login === session) showAdvice(advice);
            } catch (error) { if (login === session) message("advice-status", error.message); }
          }));
        return li;
      }));
      if (!items.length) message("advice-status", "还没有生成过建议。");
    } catch (error) { if (login === session) message("advice-status", error.message); }
  });
  $("advice-chat").addEventListener("click", async () => {
    if (!adviceId) return;
    const id = adviceId;
    const login = session;
    $("advice-chat").disabled = true;
    try {
      const result = await request(api + `/advice/${id}/conversation`, {method: "POST"});
      if (login !== session) return;
      document.querySelector('[data-page-link="assistant"]').click();
      document.dispatchEvent(new CustomEvent("learning:open-chat", {detail: result.conversation_id}));
    } catch (error) { if (login === session) message("advice-status", error.message); }
    finally { $("advice-chat").disabled = false; }
  });

  function clearNote() {
    selectedNote = null;
    selectedPractice = null;
    practiceRequest = null;
    feedbackRequest = null;
    form.reset();
    $("note-delete").hidden = true;
    $("practice-panel").hidden = true;
    $("practice-content").hidden = true;
    $("practice-list").replaceChildren();
    $("practice-answer").reset();
    $("practice-explanation").hidden = true;
    message("note-form-title", "录入错题");
    for (const id of ["note-status", "practice-status", "practice-feedback", "practice-explanation"]) message(id, "");
  }

  async function loadPractices() {
    const noteId = selectedNote?.id;
    const login = session;
    if (!noteId) return;
    const {items} = await request(api + `/notes/${noteId}/practices`);
    if (login !== session || noteId !== selectedNote?.id) return;
    $("practice-list").replaceChildren(...items.map((item) => {
      const li = element("li");
      li.append(button(`练习 #${item.id} · ${statusLabels[item.status]}`, async () => {
        if (item.status !== "completed") { message("practice-status", "请重新生成一道练习。"); return; }
        try {
          const data = await request(api + "/practices/" + item.id);
          if (login === session && noteId === selectedNote?.id) showPractice(data);
        } catch (error) { if (login === session) message("practice-status", error.message); }
      }));
      return li;
    }));
  }

  async function openNote(id) {
    const revision = ++notesRevision;
    const login = session;
    try {
      const note = await request(api + "/notes/" + id);
      if (revision !== notesRevision || login !== session) return;
      clearNote();
      selectedNote = note;
      for (const key of ["subject", "question", "own_answer", "cause", "status"]) form.elements[key].value = note[key];
      form.elements.tags.value = note.tags.join("，");
      message("note-form-title", "编辑错题");
      $("note-delete").hidden = false;
      $("practice-panel").hidden = false;
      await loadPractices();
    } catch (error) { if (login === session) message("notes-status", error.message); }
  }

  async function loadNotes(append = false) {
    if (!student()) return;
    const login = session;
    const revision = ++notesRevision;
    if (!append) { notesOffset = 0; $("notes-list").replaceChildren(); }
    const params = new URLSearchParams({offset: notesOffset});
    if ($("notes-subject").value) params.set("subject", $("notes-subject").value);
    if ($("notes-state").value) params.set("status", $("notes-state").value);
    message("notes-status", "正在载入…");
    try {
      const {items, has_more: more} = await request(api + "/notes?" + params);
      if (login !== session || revision !== notesRevision) return;
      for (const item of items) {
        const li = element("li");
        li.append(button(`${item.subject} · ${item.status === "review" ? "待复习" : "已掌握"} · ${item.question.slice(0, 45)}`,
          () => openNote(item.id)));
        $("notes-list").append(li);
      }
      notesOffset += items.length;
      $("notes-more").hidden = !more;
      message("notes-status", notesOffset ? "" : "还没有符合条件的错题。");
    } catch (error) { if (login === session) message("notes-status", error.message); }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const login = session;
    const id = selectedNote?.id;
    const body = Object.fromEntries(new FormData(form));
    body.tags = body.tags.split(/[，,]/).map((tag) => tag.trim()).filter(Boolean);
    if (id) body.expected_version = selectedNote.version;
    const save = form.querySelector('button[type="submit"]');
    save.disabled = true;
    try {
      const saved = await request(api + "/notes" + (id ? "/" + id : ""), {method: id ? "PUT" : "POST", body});
      if (login !== session) return;
      selectedNote = saved;
      await loadNotes();
      await openNote(saved.id);
      if (login === session) message("note-status", "已保存");
    } catch (error) { if (login === session) message("note-status", error.message); }
    finally { save.disabled = false; }
  });
  $("note-delete").addEventListener("click", async () => {
    if (!selectedNote || !confirm("删除这道错题和关联练习？引用它的学习建议也将失效。")) return;
    const login = session;
    const id = selectedNote.id;
    try {
      await request(api + "/notes/" + id, {method: "DELETE", body: {expected_version: selectedNote.version}});
      if (login !== session) return;
      clearNote();
      resetAdvice();
      await loadNotes();
    } catch (error) { if (login === session) message("note-status", error.message); }
  });

  function showPractice(data) {
    if (data.status !== "completed") { message("practice-status", statusLabels[data.status]); return; }
    selectedPractice = data;
    feedbackRequest = null;
    $("practice-content").hidden = false;
    $("practice-answer").reset();
    message("practice-question", data.question);
    message("practice-feedback", "");
    message("practice-explanation", "");
    $("practice-explanation").hidden = true;
    message("practice-status", "AI 生成，请独立作答后核对。");
  }
  $("practice-generate").addEventListener("click", async () => {
    if (!selectedNote) return;
    const login = session;
    const id = selectedNote.id;
    practiceRequest ??= uuid();
    $("practice-generate").disabled = true;
    message("practice-status", "正在生成练习…");
    try {
      let data = await request(api + `/notes/${id}/practices`, {method: "POST", body: {request_id: practiceRequest}});
      data = await waitForResult("/practices/", data, () => login === session && selectedNote?.id === id);
      if (!data || login !== session || selectedNote?.id !== id) return;
      showPractice(data);
      practiceRequest = null;
      await loadPractices();
    } catch (error) {
      if (login === session && selectedNote?.id === id) { message("practice-status", error.message); practiceRequest = null; }
    } finally { $("practice-generate").disabled = false; }
  });
  $("practice-answer").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!selectedPractice) return;
    const id = selectedPractice.id;
    const login = session;
    const save = event.currentTarget.querySelector('button[type="submit"]');
    feedbackRequest ??= uuid();
    save.disabled = true;
    message("practice-feedback", "正在检查…");
    try {
      let data = await request(api + `/practices/${id}/feedback`, {method: "POST", body: {
        answer: event.currentTarget.elements.answer.value, request_id: feedbackRequest,
      }});
      data = await waitForResult("/feedback/", data, () => login === session && selectedPractice?.id === id);
      if (!data || login !== session || selectedPractice?.id !== id) return;
      message("practice-feedback", `${data.content.outcome === "correct" ? "AI 判断基本正确" : "还有需要检查的步骤"}：${data.content.feedback}\n${data.content.next_step}`);
      feedbackRequest = null;
    } catch (error) { if (login === session && selectedPractice?.id === id) { message("practice-feedback", error.message); feedbackRequest = null; } }
    finally { save.disabled = false; }
  });
  $("practice-solution").addEventListener("click", async () => {
    if (!selectedPractice) return;
    const login = session;
    const id = selectedPractice.id;
    try {
      const data = await request(api + `/practices/${id}/solution`, {method: "POST"});
      if (login !== session || selectedPractice?.id !== id) return;
      $("practice-explanation").hidden = false;
      message("practice-explanation", `AI 参考解答\n${data.answer}\n解题要点\n${data.rubric}`);
    } catch (error) { if (login === session) message("practice-status", error.message); }
  });
  $("note-new").addEventListener("click", () => { notesRevision++; clearNote(); });
  $("notes-more").addEventListener("click", () => loadNotes(true));
  for (const id of ["notes-subject", "notes-state"]) $(id).addEventListener("change", () => loadNotes());
  $("notes-subject").replaceChildren(option("", "全部科目"), ...subjects.map((name) => option(name, name)));
  form.elements.subject.replaceChildren(...subjects.map((name) => option(name, name)));
  document.addEventListener("workspace:page", (event) => {
    if (event.detail === "notebook" && student()) queueMicrotask(() => loadNotes());
  });
  document.addEventListener("workspace:opened", () => {
    session++;
    activeStudent = student();
    $("learning-advice").hidden = !activeStudent;
    resetAdvice();
  });
  document.addEventListener("workspace:closed", () => {
    session++;
    activeStudent = false;
    selection = {term: "", subject: ""};
    notesRevision++;
    resetAdvice();
    clearNote();
    $("notes-list").replaceChildren();
    $("notes-more").hidden = true;
    message("notes-status", "");
  });
})();
