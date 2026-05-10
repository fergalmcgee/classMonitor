const state = {
  token: localStorage.getItem("classmonitor.token"),
  user: null,
  classes: [],
  selectedClass: null,
  sessionId: null,
  devices: [],
  adminDevices: [],
  students: [],
  memberships: [],
  rosterSearch: "",
  selectedDevices: new Set(),
  previousStatus: new Map(),
  pollTimer: null,
  adminPollTimer: null,
  broadcastStream: null,
  broadcastTimer: null,
  broadcastVideo: null,
  broadcastCanvas: null,
  broadcastUploadInFlight: false,
};

const els = {
  loginPanel: document.querySelector("#loginPanel"),
  loginForm: document.querySelector("#loginForm"),
  loginError: document.querySelector("#loginError"),
  workspace: document.querySelector("#workspace"),
  teacherName: document.querySelector("#teacherName"),
  signOutButton: document.querySelector("#signOutButton"),
  teacherWorkspace: document.querySelector("#teacherWorkspace"),
  adminPanel: document.querySelector("#adminPanel"),
  refreshAdminButton: document.querySelector("#refreshAdminButton"),
  adminSummary: document.querySelector("#adminSummary"),
  adminDevices: document.querySelector("#adminDevices"),
  csvImportForm: document.querySelector("#csvImportForm"),
  csvImportType: document.querySelector("#csvImportType"),
  csvImportFile: document.querySelector("#csvImportFile"),
  csvDefaultPassword: document.querySelector("#csvDefaultPassword"),
  csvImportHelp: document.querySelector("#csvImportHelp"),
  csvImportResult: document.querySelector("#csvImportResult"),
  rosterSearch: document.querySelector("#rosterSearch"),
  adminClassList: document.querySelector("#adminClassList"),
  adminStudentList: document.querySelector("#adminStudentList"),
  refreshClassesButton: document.querySelector("#refreshClassesButton"),
  classes: document.querySelector("#classes"),
  sessionState: document.querySelector("#sessionState"),
  sessionTitle: document.querySelector("#sessionTitle"),
  startSessionButton: document.querySelector("#startSessionButton"),
  endSessionButton: document.querySelector("#endSessionButton"),
  blankMessage: document.querySelector("#blankMessage"),
  blankSelectedButton: document.querySelector("#blankSelectedButton"),
  blankAllButton: document.querySelector("#blankAllButton"),
  unblankButton: document.querySelector("#unblankButton"),
  broadcastSelectedButton: document.querySelector("#broadcastSelectedButton"),
  broadcastAllButton: document.querySelector("#broadcastAllButton"),
  stopBroadcastButton: document.querySelector("#stopBroadcastButton"),
  alerts: document.querySelector("#alerts"),
  studentGrid: document.querySelector("#studentGrid"),
  previewDialog: document.querySelector("#previewDialog"),
  previewTitle: document.querySelector("#previewTitle"),
  largePreview: document.querySelector("#largePreview"),
  closePreviewButton: document.querySelector("#closePreviewButton"),
};

const placeholderImage =
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAwMBAdW5An8AAAAASUVORK5CYII=";

const importHelpText = {
  students: "Students CSV: school_id,name",
  memberships: "Class memberships CSV: class_name,teacher_email,student_school_id",
  device_enrollments: "Device enrollments CSV: device_name,device_uuid,student_school_id,auto_approve,notes",
  teachers: "Teachers CSV: name,email,password. Blank passwords use the default password field.",
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(state.token ? { Authorization: `Bearer ${state.token}` } : {}),
      ...(options.headers || {}),
    },
  });
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.error || "Request failed");
  }
  return payload;
}

function setAuthenticated(isAuthenticated) {
  els.loginPanel.classList.toggle("hidden", isAuthenticated);
  els.workspace.classList.toggle("hidden", !isAuthenticated);
}

async function login(email, password) {
  const payload = await api("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  state.token = payload.token;
  state.user = payload.user;
  localStorage.setItem("classmonitor.token", state.token);
  els.teacherName.textContent = payload.user.name;
  setAuthenticated(true);
  await loadDashboardForRole();
}

async function restoreSession() {
  if (!state.token) {
    setAuthenticated(false);
    return;
  }
  try {
    const payload = await api("/api/me");
    state.user = payload.user;
    els.teacherName.textContent = payload.user.name;
    setAuthenticated(true);
    await loadDashboardForRole();
  } catch (_error) {
    signOut();
  }
}

function signOut() {
  localStorage.removeItem("classmonitor.token");
  state.token = null;
  state.user = null;
  state.selectedClass = null;
  state.sessionId = null;
  state.selectedDevices.clear();
  stopTeacherBroadcastCapture();
  stopPolling();
  stopAdminPolling();
  setAuthenticated(false);
}

async function loadDashboardForRole() {
  const isAdmin = state.user?.role === "admin";
  els.teacherWorkspace.classList.toggle("hidden", isAdmin);
  els.adminPanel.classList.toggle("hidden", !isAdmin);
  if (isAdmin) {
    stopPolling();
    await loadAdminData();
    startAdminPolling();
  } else {
    stopAdminPolling();
    await loadClasses();
  }
}

async function loadClasses() {
  const payload = await api("/api/classes");
  state.classes = payload.classes;
  renderClasses();
}

function renderClasses() {
  els.classes.replaceChildren();
  for (const klass of state.classes) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "class-button";
    if (state.selectedClass?.id === klass.id) {
      button.classList.add("active");
    }
    button.innerHTML = `<strong></strong><span></span>`;
    button.querySelector("strong").textContent = klass.class_name;
    button.querySelector("span").textContent = klass.active_session_id
      ? `Session ${klass.active_session_id} active`
      : "Ready";
    button.addEventListener("click", () => selectClass(klass));
    els.classes.append(button);
  }
}

function selectClass(klass) {
  state.selectedClass = klass;
  state.sessionId = klass.active_session_id;
  state.selectedDevices.clear();
  state.devices = [];
  renderClasses();
  renderSessionHeader();
  if (state.sessionId) {
    startPolling();
  } else {
    stopPolling();
    renderDevices();
  }
}

function renderSessionHeader() {
  const hasClass = Boolean(state.selectedClass);
  const hasSession = Boolean(state.sessionId);
  els.sessionTitle.textContent = hasClass ? state.selectedClass.class_name : "Select a class";
  els.sessionState.textContent = hasSession ? `Session ${state.sessionId} active` : "No active session";
  els.startSessionButton.disabled = !hasClass || hasSession;
  els.endSessionButton.disabled = !hasSession;
  setCommandState();
}

function setCommandState() {
  const hasSession = Boolean(state.sessionId);
  const hasSelection = state.selectedDevices.size > 0;
  els.blankSelectedButton.disabled = !hasSession || !hasSelection;
  els.blankAllButton.disabled = !hasSession || state.devices.length === 0;
  els.unblankButton.disabled = !hasSession || state.devices.length === 0;
  els.broadcastSelectedButton.disabled = !hasSession || !hasSelection;
  els.broadcastAllButton.disabled = !hasSession || state.devices.length === 0;
  els.stopBroadcastButton.disabled = !hasSession || state.devices.length === 0;
}

async function startSession() {
  if (!state.selectedClass) return;
  const payload = await api("/api/sessions", {
    method: "POST",
    body: JSON.stringify({ class_id: state.selectedClass.id }),
  });
  state.sessionId = payload.id;
  state.selectedClass.active_session_id = payload.id;
  renderClasses();
  renderSessionHeader();
  startPolling();
}

async function endSession() {
  if (!state.sessionId) return;
  stopTeacherBroadcastCapture();
  await api(`/api/sessions/${state.sessionId}/end`, { method: "POST", body: "{}" });
  state.sessionId = null;
  state.devices = [];
  state.selectedDevices.clear();
  if (state.selectedClass) {
    state.selectedClass.active_session_id = null;
  }
  stopPolling();
  renderClasses();
  renderSessionHeader();
  renderDevices();
}

function startPolling() {
  stopPolling();
  refreshDevices();
  state.pollTimer = setInterval(refreshDevices, 3000);
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

function startAdminPolling() {
  stopAdminPolling();
  state.adminPollTimer = setInterval(loadAdminData, 5000);
}

function stopAdminPolling() {
  if (state.adminPollTimer) {
    clearInterval(state.adminPollTimer);
    state.adminPollTimer = null;
  }
}

async function loadAdminData() {
  const [devicesPayload, studentsPayload, classesPayload, membershipsPayload] = await Promise.all([
    api("/api/devices"),
    api("/api/students"),
    api("/api/classes"),
    api("/api/class-memberships"),
  ]);
  state.adminDevices = devicesPayload.devices;
  state.students = studentsPayload.students;
  state.classes = classesPayload.classes;
  state.memberships = membershipsPayload.memberships;
  renderAdminDevices();
  renderAdminRoster();
}

function renderAdminDevices() {
  const pendingCount = state.adminDevices.filter((device) => !device.approved).length;
  const onlineCount = state.adminDevices.filter((device) => device.status === "online").length;
  const assignedCount = state.adminDevices.filter((device) => device.assigned_student_id).length;
  els.adminSummary.innerHTML = `
    <span class="summary-pill">${state.adminDevices.length} devices</span>
    <span class="summary-pill">${pendingCount} pending</span>
    <span class="summary-pill">${onlineCount} online</span>
    <span class="summary-pill">${assignedCount} assigned</span>
  `;

  els.adminDevices.replaceChildren();
  if (state.adminDevices.length === 0) {
    els.adminDevices.innerHTML = "<p>No devices have registered yet.</p>";
    return;
  }

  for (const device of state.adminDevices) {
    const row = document.createElement("article");
    row.className = "admin-device-row";
    row.innerHTML = `
      <div class="admin-device-main">
        <div class="admin-device-title">
          <h3></h3>
          <span class="approval"></span>
          <span class="status"></span>
        </div>
        <div class="admin-device-meta">
          <span class="uuid-text"></span>
          <span class="device-os"></span>
          <span class="device-seen"></span>
        </div>
        <p class="tile-meta"></p>
      </div>
      <div class="admin-device-actions">
        <select aria-label="Assigned student"></select>
        <button class="secondary approve-button" type="button">Approve</button>
        <button type="button" class="assign-button">Save</button>
      </div>
    `;

    row.querySelector("h3").textContent = device.device_name;
    const approval = row.querySelector(".approval");
    approval.textContent = device.approved ? "Approved" : "Pending";
    approval.classList.add(device.approved ? "approved" : "pending");

    const status = row.querySelector(".status");
    status.textContent = device.status;
    status.classList.add(device.status);

    row.querySelector(".uuid-text").textContent = device.device_uuid;
    row.querySelector(".device-os").textContent =
      `${device.os_type} ${device.os_version} · ${device.app_version}`;
    row.querySelector(".device-seen").textContent = device.last_seen
      ? `Last seen ${device.last_seen}`
      : "Not seen yet";
    row.querySelector(".tile-meta").textContent = device.assigned_student_name
      ? `Assigned to ${device.assigned_student_name} (${device.assigned_student_school_id || "no school id"})`
      : "Unassigned";

    const select = row.querySelector("select");
    select.append(new Option("Unassigned", ""));
    for (const student of state.students) {
      const option = new Option(`${student.name} (${student.school_id || "no id"})`, student.id);
      option.selected = student.id === device.assigned_student_id;
      select.append(option);
    }

    const approveButton = row.querySelector(".approve-button");
    approveButton.disabled = Boolean(device.approved);
    approveButton.addEventListener("click", async () => {
      await approveDevice(device.id);
    });

    row.querySelector(".assign-button").addEventListener("click", async () => {
      await assignDevice(device.id, select.value);
    });

    els.adminDevices.append(row);
  }
}

async function approveDevice(deviceId) {
  await api(`/api/devices/${deviceId}/approve`, {
    method: "POST",
    body: "{}",
  });
  await loadAdminData();
}

async function assignDevice(deviceId, studentId) {
  await api(`/api/devices/${deviceId}/assign`, {
    method: "POST",
    body: JSON.stringify({ student_id: studentId ? Number(studentId) : null }),
  });
  await loadAdminData();
}

async function importCsv(event) {
  event.preventDefault();
  els.csvImportResult.textContent = "";
  const file = els.csvImportFile.files[0];
  if (!file) {
    els.csvImportResult.textContent = "Choose a CSV file first.";
    return;
  }
  try {
    const payload = {
      import_type: els.csvImportType.value,
      csv_text: await file.text(),
      default_password: els.csvDefaultPassword.value,
    };
    const result = await api("/api/import-roster", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    els.csvImportResult.textContent = `Imported ${result.imported} rows.`;
    els.csvImportForm.reset();
    els.csvDefaultPassword.value = "changeme";
    renderImportHelp();
    await loadAdminData();
  } catch (error) {
    els.csvImportResult.textContent = error.message;
  }
}

function renderImportHelp() {
  els.csvImportHelp.textContent = importHelpText[els.csvImportType.value] || "";
  els.csvDefaultPassword.disabled = els.csvImportType.value !== "teachers";
}

function renderAdminRoster() {
  const query = state.rosterSearch.trim().toLowerCase();
  renderAdminClassList(query);
  renderAdminStudentList(query);
}

function renderAdminClassList(query) {
  els.adminClassList.replaceChildren();
  const classes = state.classes
    .map((klass) => ({
      ...klass,
      memberships: state.memberships.filter((membership) => membership.class_id === klass.id),
    }))
    .filter((klass) => {
      if (!query) return true;
      return [
        klass.class_name,
        klass.teacher_name,
        ...klass.memberships.map((membership) => membership.student_name),
        ...klass.memberships.map((membership) => membership.student_school_id),
      ]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(query));
    });

  if (classes.length === 0) {
    els.adminClassList.innerHTML = "<p>No matching classes.</p>";
    return;
  }

  for (const klass of classes) {
    const card = document.createElement("article");
    card.className = "roster-card";
    const title = document.createElement("h4");
    title.textContent = klass.class_name;
    const meta = document.createElement("p");
    meta.className = "tile-meta";
    meta.textContent = `${klass.teacher_name || "No teacher"} · ${klass.memberships.length} students`;
    const list = document.createElement("ul");
    for (const membership of klass.memberships) {
      const item = document.createElement("li");
      item.textContent = `${membership.student_name} (${membership.student_school_id || "no id"})`;
      list.append(item);
    }
    card.append(title, meta, list);
    els.adminClassList.append(card);
  }
}

function renderAdminStudentList(query) {
  els.adminStudentList.replaceChildren();
  const students = state.students
    .map((student) => ({
      ...student,
      memberships: state.memberships.filter((membership) => membership.student_id === student.id),
      devices: state.adminDevices.filter((device) => device.assigned_student_id === student.id),
    }))
    .filter((student) => {
      if (!query) return true;
      return [
        student.name,
        student.school_id,
        ...student.memberships.map((membership) => membership.class_name),
        ...student.memberships.map((membership) => membership.teacher_name),
        ...student.devices.map((device) => device.device_name),
      ]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(query));
    });

  if (students.length === 0) {
    els.adminStudentList.innerHTML = "<p>No matching students.</p>";
    return;
  }

  for (const student of students) {
    const card = document.createElement("article");
    card.className = "roster-card";
    const title = document.createElement("h4");
    title.textContent = `${student.name} (${student.school_id || "no id"})`;
    const meta = document.createElement("p");
    meta.className = "tile-meta";
    const deviceText = student.devices.length
      ? `${student.devices.length} assigned device${student.devices.length === 1 ? "" : "s"}`
      : "No assigned device";
    meta.textContent = `${student.memberships.length} classes · ${deviceText}`;
    const list = document.createElement("ul");
    for (const membership of student.memberships) {
      const item = document.createElement("li");
      item.textContent = `${membership.class_name} · ${membership.teacher_name || "No teacher"}`;
      list.append(item);
    }
    if (student.devices.length) {
      for (const device of student.devices) {
        const item = document.createElement("li");
        item.textContent = `Device: ${device.device_name} · ${device.status}`;
        list.append(item);
      }
    }
    card.append(title, meta, list);
    els.adminStudentList.append(card);
  }
}

async function refreshDevices() {
  if (!state.sessionId) return;
  const payload = await api(`/api/sessions/${state.sessionId}/devices`);
  for (const device of payload.devices) {
    const previous = state.previousStatus.get(device.id);
    if (previous && previous !== "offline" && device.status === "offline") {
      addAlert(`${device.student_name || device.device_name} disconnected`);
    }
    state.previousStatus.set(device.id, device.status);
  }
  state.devices = payload.devices;
  renderDevices();
  setCommandState();
}

function renderDevices() {
  els.studentGrid.replaceChildren();
  if (!state.sessionId) {
    els.studentGrid.innerHTML = "<p>Select or start a class session.</p>";
    return;
  }
  if (state.devices.length === 0) {
    els.studentGrid.innerHTML = "<p>Waiting for student devices.</p>";
    return;
  }
  for (const device of state.devices) {
    const tile = document.createElement("article");
    tile.className = "student-tile";
    const dataUrl = device.image_base64
      ? `data:${device.mime_type};base64,${device.image_base64}`
      : placeholderImage;
    tile.innerHTML = `
      <button class="preview-button" type="button" aria-label="Open preview">
        <img alt="Student screen preview">
      </button>
      <div class="tile-body">
        <div class="student-row">
          <label>
            <input type="checkbox">
            <span class="student-name"></span>
          </label>
          <span class="status"></span>
        </div>
        <p class="tile-meta"></p>
      </div>
    `;
    const img = tile.querySelector("img");
    img.src = dataUrl;
    const checkbox = tile.querySelector("input");
    checkbox.checked = state.selectedDevices.has(device.id);
    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        state.selectedDevices.add(device.id);
      } else {
        state.selectedDevices.delete(device.id);
      }
      setCommandState();
    });
    tile.querySelector(".student-name").textContent = device.student_name || device.device_name;
    const status = tile.querySelector(".status");
    status.textContent = device.status;
    status.classList.add(device.status);
    tile.querySelector(".tile-meta").textContent =
      `${device.device_name} · ${device.os_type} ${device.os_version}`;
    tile.querySelector(".preview-button").addEventListener("click", () => {
      els.previewTitle.textContent = device.student_name || device.device_name;
      els.largePreview.src = dataUrl;
      els.previewDialog.showModal();
    });
    els.studentGrid.append(tile);
  }
}

function addAlert(message) {
  const alert = document.createElement("div");
  alert.className = "alert";
  alert.textContent = message;
  els.alerts.prepend(alert);
  while (els.alerts.children.length > 5) {
    els.alerts.lastElementChild.remove();
  }
}

async function sendCommand(commandType, target) {
  if (!state.sessionId) return;
  await api(`/api/sessions/${state.sessionId}/commands`, {
    method: "POST",
    body: JSON.stringify({
      command_type: commandType,
      target,
      device_ids: [...state.selectedDevices],
      message: els.blankMessage.value,
    }),
  });
  addAlert(`${commandType.replace("_", " ")} sent`);
}

async function startTeacherBroadcast(target) {
  if (!state.sessionId) return;
  if (!navigator.mediaDevices?.getDisplayMedia) {
    addAlert("Screen sharing is not available in this browser");
    return;
  }
  try {
    await startTeacherBroadcastCapture();
    await uploadBroadcastFrame();
    await sendCommand("start_broadcast", target);
    addAlert("Broadcast started");
  } catch (error) {
    stopTeacherBroadcastCapture();
    addAlert(error.message || "Broadcast could not start");
  }
}

async function stopTeacherBroadcast() {
  stopTeacherBroadcastCapture();
  await sendCommand("stop_broadcast", "all");
}

async function startTeacherBroadcastCapture() {
  stopTeacherBroadcastCapture();
  const stream = await navigator.mediaDevices.getDisplayMedia({
    video: { frameRate: 1 },
    audio: false,
  });
  state.broadcastStream = stream;
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  video.srcObject = stream;
  state.broadcastVideo = video;
  state.broadcastCanvas = document.createElement("canvas");
  stream.getVideoTracks().forEach((track) => {
    track.addEventListener("ended", () => {
      stopTeacherBroadcastCapture();
      addAlert("Broadcast sharing stopped");
    });
  });
  await video.play();
  state.broadcastTimer = setInterval(() => {
    uploadBroadcastFrame().catch((error) => addAlert(error.message || "Broadcast upload failed"));
  }, 1500);
}

function stopTeacherBroadcastCapture() {
  if (state.broadcastTimer) {
    clearInterval(state.broadcastTimer);
    state.broadcastTimer = null;
  }
  if (state.broadcastStream) {
    state.broadcastStream.getTracks().forEach((track) => track.stop());
    state.broadcastStream = null;
  }
  state.broadcastVideo = null;
  state.broadcastCanvas = null;
  state.broadcastUploadInFlight = false;
}

async function uploadBroadcastFrame() {
  if (!state.sessionId || !state.broadcastVideo || !state.broadcastCanvas || state.broadcastUploadInFlight) {
    return;
  }
  const video = state.broadcastVideo;
  if (!video.videoWidth || !video.videoHeight) {
    return;
  }
  state.broadcastUploadInFlight = true;
  try {
    const maxWidth = 1280;
    const scale = Math.min(1, maxWidth / video.videoWidth);
    const canvas = state.broadcastCanvas;
    canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
    canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
    const context = canvas.getContext("2d");
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.58);
    const imageBase64 = dataUrl.split(",", 2)[1];
    await api(`/api/sessions/${state.sessionId}/broadcast-frame`, {
      method: "POST",
      body: JSON.stringify({
        mime_type: "image/jpeg",
        image_base64: imageBase64,
      }),
    });
  } finally {
    state.broadcastUploadInFlight = false;
  }
}

els.loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  els.loginError.textContent = "";
  const form = new FormData(els.loginForm);
  try {
    await login(form.get("email"), form.get("password"));
  } catch (error) {
    els.loginError.textContent = error.message;
  }
});

els.signOutButton.addEventListener("click", signOut);
els.csvImportForm.addEventListener("submit", importCsv);
els.csvImportType.addEventListener("change", renderImportHelp);
els.refreshAdminButton.addEventListener("click", loadAdminData);
els.rosterSearch.addEventListener("input", () => {
  state.rosterSearch = els.rosterSearch.value;
  renderAdminRoster();
});
els.refreshClassesButton.addEventListener("click", loadClasses);
els.startSessionButton.addEventListener("click", startSession);
els.endSessionButton.addEventListener("click", endSession);
els.blankSelectedButton.addEventListener("click", () => sendCommand("blank", "selected"));
els.blankAllButton.addEventListener("click", () => sendCommand("blank", "all"));
els.unblankButton.addEventListener("click", () => sendCommand("unblank", "all"));
els.broadcastSelectedButton.addEventListener("click", () => startTeacherBroadcast("selected"));
els.broadcastAllButton.addEventListener("click", () => startTeacherBroadcast("all"));
els.stopBroadcastButton.addEventListener("click", stopTeacherBroadcast);
els.closePreviewButton.addEventListener("click", () => els.previewDialog.close());

renderImportHelp();
restoreSession();
