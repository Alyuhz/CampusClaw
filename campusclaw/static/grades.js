(() => {
  const api = "/api/v1/grades";
  const colors = ["#a02b37", "#235f9d", "#237c60", "#8759a1", "#926012", "#177884", "#c14b1e", "#4e6530", "#725d55"];
  const option = (key, label) => new Option(label, String(key));
  const termLabel = ({year, semester}) => `${year} 年第${semester === 1 ? "一" : "二"}学期`;
  const scope = $("grades-scope");
  const term = $("grades-term");
  const subject = $("grades-subject");
  const view = $("grades-view");
  const bind = $("grades-bind");
  const importForm = $("grades-import");
  const status = $("grades-status");
  const importStatus = $("grades-import-status");
  const gradeFormat = $("grades-format");
  const confirmBatch = $("grades-batch-confirm");
  const batchRows = $("grades-batch-rows");
  const batchStatus = $("grades-batch-status");
  let preview = null;
  let accountRequest = null;
  let uploadRevision = 0;
  const svgNS = "http://www.w3.org/2000/svg";
  let session = 0;
  let query = 0;
  let offset = 0;
  let subjects = {};
  let ready = false;

  const params = () => new URLSearchParams(scope.value ? {student_id: scope.value} : {});
  const isClass = () => state.user?.role === "teacher" && !scope.value;

  function node(tag, attrs, text) {
    const element = document.createElementNS(svgNS, tag);
    for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
    if (text !== undefined) element.textContent = text;
    return element;
  }

  function draw(items) {
    const chart = $("grades-chart");
    const tooltip = $("grades-tooltip");
    const legend = $("grades-legend");
    chart.replaceChildren();
    legend.replaceChildren();
    tooltip.textContent = "";
    const exams = [...new Map(items.map((item) => [item.exam_id, item])).values()];
    const displayed = subject.value ? [subject.value] : Object.keys(subjects);
    const hasScores = items.some((item) => item.count);
    $("grades-chart-caption").textContent = hasScores
      ? `${subject.value ? "单科原始分" : "全科得分率"} · 按考试导入顺序` : "暂无可分析成绩";
    if (!hasScores) return;
    const series = new Map(items.map((item) => [`${item.exam_id}:${item.subject}`, item]));
    const width = Math.max(640, exams.length * 132 + 110);
    const allSubjects = !subject.value;
    const height = allSubjects ? 420 : 272;
    const bottom = height - 52;
    const plotHeight = bottom - 30;
    const percentages = items.filter((item) => item.count).map((item) => item.percent);
    const low = Math.min(...percentages);
    const high = Math.max(...percentages);
    const padding = Math.max(5, (high - low) * 0.15);
    const lower = allSubjects ? Math.max(0, Math.floor((low - padding) / 5) * 5) : 0;
    const upper = allSubjects ? Math.min(100, Math.ceil((high + padding) / 5) * 5) : subjects[subject.value];
    if (allSubjects) $("grades-chart-caption").textContent += ` · 纵轴自动缩放 ${lower}%–${upper}%`;
    const svg = node("svg", {viewBox: `0 0 ${width} ${height}`, role: "group", "aria-label": "考情分析图表"});
    svg.style.minWidth = exams.length > 4 ? `${width}px` : "";
    const spreadWidth = (displayed.length - 1) * 7;
    const left = 60 + spreadWidth;
    const right = width - 24 - spreadWidth;
    const x = (i) => exams.length === 1 ? (left + right) / 2
      : left + i * (right - left) / (exams.length - 1);
    const y = (value) => bottom - plotHeight * (value - lower) / (upper - lower);
    for (let i = 0; i <= 5; i++) {
      const value = lower + (upper - lower) * i / 5;
      svg.append(
        node("line", {x1: 45, x2: width - 20, y1: y(value), y2: y(value), stroke: "#ded8d8"}),
        node("text", {x: 9, y: y(value) + 4, "font-size": 12, class: "grade-axis-label"}, `${Number(value.toFixed(1))}${subject.value ? "" : "%"}`)
      );
    }
    for (const [i, exam] of exams.entries()) {
      svg.append(node("text", {x: x(i), y: bottom + 24, "text-anchor": "middle", "font-size": 12},
        exam.title.length > 7 ? exam.title.slice(0, 6) + "…" : exam.title));
    }
    for (const [index, course] of displayed.entries()) {
      let previous;
      const color = colors[index];
      const key = document.createElement("span");
      key.style.setProperty("--series-color", color);
      key.textContent = course;
      legend.append(key);
      exams.forEach((exam, i) => {
        const row = series.get(`${exam.exam_id}:${course}`);
        if (!row?.count) { previous = undefined; return; }
        const spread = (index - (displayed.length - 1) / 2) * 14;
        const point = [x(i) + spread, y(subject.value ? row.score : row.percent)];
        if (previous) svg.append(node("line", {
          x1: previous[0], y1: previous[1], x2: point[0], y2: point[1], stroke: color, "stroke-width": 2
        }));
        const detail = `${row.title} · ${course} · ${isClass() ? "均分 " : ""}${row.score}/${row.maximum} · ${row.percent}%${isClass() ? ` · ${row.count} 人` : ""}`;
        const dot = node("circle", {cx: point[0], cy: point[1], r: 5, fill: color,
          stroke: "white", class: "grade-point", tabindex: "0", role: "img", "aria-label": detail});
        for (const event of ["mouseenter", "focus", "click"]) {
          dot.addEventListener(event, () => { tooltip.textContent = detail; });
        }
        svg.append(dot);
        previous = point;
      });
    }
    chart.append(svg);
  }

  function rows(items, append) {
    const body = $("grades-rows");
    if (!append) body.replaceChildren();
    $("grade-last-column").textContent = isClass() ? "有效人数" : "得分率";
    for (const item of items.filter((row) => row.subject !== null)) {
      const tr = document.createElement("tr");
      const last = isClass() ? item.count : `${item.percent ?? Number((item.score / item.maximum * 100).toFixed(2))}%`;
      for (const text of [termLabel(item), item.title, item.subject, `${item.score}/${item.maximum}`, last]) {
        const cell = tr.insertCell();
        cell.textContent = text;
      }
      body.append(tr);
    }
  }

  async function load(append = false) {
    if (!state.user || !ready) return;
    const version = ++query;
    document.dispatchEvent(new CustomEvent("grades:selection", {
      detail: {term: term.value, subject: subject.value}
    }));
    if (!append) {
      offset = 0;
      rows([], false);
      draw([]);
    }
    $("grades-more").hidden = true;
    const requestParams = params();
    const analysis = view.value === "analysis" || isClass();
    $("grades-chart-box").hidden = !analysis;
    if (term.value) {
      const [year, semester] = term.value.split("-");
      requestParams.set("year", year);
      requestParams.set("semester", semester);
    } else if (analysis) {
      document.dispatchEvent(new CustomEvent("grades:selection", {detail: {term: "", subject: ""}}));
      status.textContent = "暂无学期成绩";
      return;
    }
    if (subject.value) requestParams.set("subject", subject.value);
    if (!analysis) requestParams.set("offset", offset);
    status.textContent = "正在载入成绩…";
    try {
      const data = await request(api + (analysis ? "/analysis?" : "/history?") + requestParams);
      if (version !== query) return;
      rows(data.items, append);
      if (analysis) draw(data.items);
      offset += data.items.length;
      $("grades-more").hidden = !data.has_more;
      status.textContent = data.items.some((row) => row.subject !== null) ? "" : "暂无成绩记录";
    } catch (error) {
      if (version === query) status.textContent = error.message;
    }
  }

  async function loadTerms() {
    const version = ++query;
    const {items, subjects: maxima} = await request(api + "/terms?" + params());
    if (version !== query) return;
    subjects = maxima;
    const previous = term.value;
    term.replaceChildren(...items.map((item) => option(`${item.year}-${item.semester}`, termLabel(item))));
    if (!isClass() && view.value === "history") term.prepend(option("", "全部学期"));
    if (Array.from(term.options).some((item) => item.value === previous)) term.value = previous;
    const selected = subject.value;
    subject.replaceChildren(option("", "全科"), ...Object.keys(subjects).map((name) => option(name, name)));
    subject.value = selected;
    await load();
  }

  async function loadStudents() {
    const current = session;
    const {items} = await request(api + "/students");
    if (current !== session) return;
    const previous = scope.value;
    scope.replaceChildren(option("", "班级总体"), ...items.map((item) => option(item.id, item.username)));
    if (Array.from(scope.options).some((item) => item.value === previous)) scope.value = previous;
    bind.elements.student_id.replaceChildren(option("", "选择尚未绑定的学生账号"),
      ...items.filter((item) => !item.student_number).map((item) => option(item.id, item.username)));
  }

  function refresh() {
    loadTerms().catch((error) => { status.textContent = error.message; });
  }

  async function activate() {
    if (!state.user || ready) return;
    const current = session;
    ready = true;
    const teacher = state.user.role === "teacher";
    $("grades-teacher").hidden = !teacher;
    $("grades-scope-label").hidden = !teacher;
    view.disabled = isClass();
    try {
      if (teacher) await loadStudents();
      if (current === session) await loadTerms();
    } catch (error) {
      if (current === session) status.textContent = error.message;
    }
  }

  document.addEventListener("workspace:page", (e) => { if (e.detail === "grades") activate(); });
  document.addEventListener("workspace:closed", () => {
    session++;
    query++;
    ready = false;
    scope.replaceChildren();
    term.replaceChildren();
    view.value = "analysis";
    rows([], false);
    draw([]);
    bind.reset();
    importForm.reset();
    clearPreview();
    updateFormat();
    importForm.elements.year.value = new Date().getFullYear();
    importStatus.textContent = "";
    $("grades-import-errors").replaceChildren();
  });
  scope.addEventListener("change", () => {
    if (isClass()) view.value = "analysis";
    view.disabled = isClass();
    refresh();
  });
  view.addEventListener("change", refresh);
  term.addEventListener("change", () => load());
  subject.addEventListener("change", () => load());
  $("grades-more").addEventListener("click", () => load(true));
  importForm.elements.year.value = new Date().getFullYear();

  bind.addEventListener("submit", async (event) => {
    event.preventDefault();
    const fields = new FormData(bind);
    const id = fields.get("student_id");
    fields.delete("student_id");
    const button = bind.querySelector('button[type="submit"]');
    const current = session;
    button.disabled = true;
    try {
      await request(api + `/students/${id}/binding`, {method: "POST", body: Object.fromEntries(fields)});
      if (current !== session) return;
      bind.reset();
      importStatus.textContent = "已绑定学生";
      await loadStudents();
    } catch (error) {
      if (current === session) importStatus.textContent = error.message;
    } finally { button.disabled = false; }
  });

  function clearPreview() {
    preview = null;
    accountRequest = null;
    uploadRevision++;
    batchRows.replaceChildren();
    batchStatus.textContent = "";
    $("grades-batch-preview").hidden = true;
    confirmBatch.disabled = true;
  }

  function updateFormat() {
    const wide = gradeFormat.value === "wide";
    const account = gradeFormat.value === "account";
    bind.hidden = account;
    $("grades-file-help").textContent = account
      ? "CSV 或 XLSX。第一列填学生登录账号，后面填各科成绩；无需学号、姓名或手动绑定。"
      : "旧版兼容格式：需要学号、姓名及本班学生绑定；账号表不需要这些步骤。";
    $("grades-submit").textContent = account ? "导入并保存成绩" : wide ? "预览整班成绩" : "导入成绩";
    $("grades-xlsx-template").hidden = !wide && !account;
  }

  function showImportError(error) {
    importStatus.textContent = error.data?.error_count
      ? `${error.message}（${error.data.error_count} 处）` : error.message;
    $("grades-import-errors").replaceChildren();
    for (const item of error.data?.errors || []) {
      const li = document.createElement("li");
      li.textContent = `第 ${item.line} 行 · ${item.field} · ${item.message}`;
      $("grades-import-errors").append(li);
    }
  }

  function selectedBindings() {
    const selectors = Array.from(batchRows.querySelectorAll("select"));
    const ids = selectors.map((select) => select.value).filter(Boolean);
    if (new Set(ids).size !== ids.length) {
      batchStatus.textContent = "请为每个学号选择不同的学生账号。";
      return null;
    }
    if (ids.length !== selectors.length) {
      batchStatus.textContent = `还有 ${selectors.length - ids.length} 名学生待匹配。`;
      return null;
    }
    batchStatus.textContent = "";
    return Object.fromEntries(selectors.map((select) => [select.dataset.number, Number(select.value)]));
  }

  function showPreview(result, file) {
    preview = {token: result.preview_token, file};
    $("grades-batch-summary").textContent =
      `${result.student_count} 名学生 · ${result.count} 条成绩 · ${result.missing_count} 项未录入`;
    for (const student of result.students) {
      const tr = batchRows.insertRow();
      const scores = Object.entries(student.scores).map(
        ([course, score]) => `${course} ${score}`
      ).join(" · ");
      for (const text of [student.student_number, student.name, scores]) {
        tr.insertCell().textContent = text;
      }
      const account = tr.insertCell();
      if (student.student_id) {
        account.textContent = student.username + "（已绑定）";
        continue;
      }
      const select = document.createElement("select");
      select.dataset.number = student.student_number;
      select.setAttribute("aria-label", `匹配账号 ${student.student_number} ${student.name}`);
      select.replaceChildren(option("", "请选择本班学生"), ...result.available.map(
        (candidate) => option(candidate.id, candidate.username)
      ));
      select.addEventListener("change", () => { confirmBatch.disabled = !selectedBindings(); });
      account.append(select);
    }
    $("grades-batch-preview").hidden = false;
    confirmBatch.disabled = !selectedBindings();
  }

  importForm.addEventListener("change", () => {
    clearPreview();
    updateFormat();
    importStatus.textContent = "";
    $("grades-import-errors").replaceChildren();
  });
  importForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const pendingAccountRequest = accountRequest;
    clearPreview();
    accountRequest = pendingAccountRequest;
    const current = uploadRevision;
    const wide = gradeFormat.value === "wide";
    const account = gradeFormat.value === "account";
    const button = $("grades-submit");
    const formData = new FormData(importForm);
    if (account) { accountRequest ??= crypto.randomUUID(); formData.set("request_id", accountRequest); }
    button.disabled = true;
    $("grades-import-errors").replaceChildren();
    try {
      const result = await request(api + (account ? "/accounts/exams" : wide ? "/batch/preview" : "/exams"), {
        method: "POST", body: formData,
      });
      if (current !== uploadRevision) return;
      if (wide) {
        importStatus.textContent = "请核对预览并确认导入";
        showPreview(result, formData.get("file"));
      } else {
        importStatus.textContent = account
          ? `已保存 ${result.student_count} 名学生的 ${result.count} 条成绩，换账号或刷新后仍保留`
          : `已导入 ${result.count} 条成绩`;
        if (account) await loadStudents();
        refresh();
      }
    } catch (error) {
      if (current === uploadRevision) showImportError(error);
    } finally { button.disabled = false; }
  });

  confirmBatch.addEventListener("click", async () => {
    if (!preview) return;
    const bindings = selectedBindings();
    if (!bindings) return;
    const current = uploadRevision;
    const body = new FormData();
    body.set("preview_token", preview.token);
    body.set("file", preview.file);
    body.set("bindings", JSON.stringify(bindings));
    confirmBatch.disabled = true;
    for (const field of batchRows.querySelectorAll("select")) field.disabled = true;
    try {
      const result = await request(api + "/batch/confirm", {method: "POST", body});
      if (current !== uploadRevision) return;
      clearPreview();
      importStatus.textContent = `已导入 ${result.student_count} 名学生的 ${result.count} 条成绩`;
      await loadStudents();
      if (current + 1 === uploadRevision) refresh();
    } catch (error) {
      if (current === uploadRevision) {
        showImportError(error);
        for (const field of batchRows.querySelectorAll("select")) field.disabled = false;
        confirmBatch.disabled = !selectedBindings();
      }
    }
  });

  async function downloadTemplate(format) {
    const wide = gradeFormat.value === "wide";
    const account = gradeFormat.value === "account";
    const endpoint = account ? `/accounts/template/${format}` : wide ? `/batch/template/${format}` : "/template";
    try {
      const response = await fetch(api + endpoint, {headers: {Authorization: `Bearer ${state.token}`}});
      if (!response.ok) throw new Error("模板下载失败");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = account ? `account-grades.${format}` : wide ? `class-grades.${format}` : "grade-template.csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) { importStatus.textContent = error.message; }
  }
  updateFormat();
  $("grades-template").addEventListener("click", () => downloadTemplate("csv"));
  $("grades-xlsx-template").addEventListener("click", () => downloadTemplate("xlsx"));
})();
