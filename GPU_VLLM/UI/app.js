const byId = (id) => document.getElementById(id)
function readLastLaunch() {
  try {
    const saved = sessionStorage.getItem("gpu-vllm-last-launch")
    if (!saved) return null
    const value = JSON.parse(saved)
    return value && value.pid && value.config ? value : null
  } catch {
    return null
  }
}

function saveLastLaunch() {
  try {
    if (state.lastLaunch) sessionStorage.setItem("gpu-vllm-last-launch", JSON.stringify(state.lastLaunch))
    else sessionStorage.removeItem("gpu-vllm-last-launch")
  } catch {
    // Session storage is optional; monitoring still works while this page stays open.
  }
}


const state = { connected: false, session: null, serviceState: "stopped", lastLaunch: readLastLaunch(), logsLoading: false, defaultAuth: false, defaultConnection: null, gpus: [], pollTimer: null }
const processCommands = new Map()

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((item) => item.msg).join("; ")
      : data.detail || `Yêu cầu thất bại (${response.status})`
    throw new Error(detail)
  }
  return data
}

function notify(message, kind = "") {
  const notice = byId("notice")
  notice.textContent = message
  notice.className = `notice ${kind}`.trim()
  notice.hidden = false
  window.clearTimeout(notify.timer)
  notify.timer = window.setTimeout(() => { notice.hidden = true }, 6500)
}
function setTab(name) {
  for (const button of document.querySelectorAll("[data-tab-target]")) {
    const selected = button.dataset.tabTarget === name
    button.setAttribute("aria-selected", String(selected))
    button.tabIndex = selected ? 0 : -1
  }
  for (const panel of document.querySelectorAll("[data-tab-panel]")) {
    panel.hidden = panel.dataset.tabPanel !== name
  }
}

for (const button of document.querySelectorAll("[data-tab-target]")) {
  button.addEventListener("click", () => {
    const name = button.dataset.tabTarget
    setTab(name)
    if (name === "vllm" && state.connected) {
      const wasOpen = byId("logs").open
      byId("logs").open = true
      if (wasOpen) refreshLogs()
    }
  })
  button.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return
    event.preventDefault()
    const tabs = [...document.querySelectorAll("[data-tab-target]")]
    const direction = event.key === "ArrowRight" ? 1 : -1
    const index = tabs.indexOf(button)
    const next = tabs[(index + direction + tabs.length) % tabs.length]
    setTab(next.dataset.tabTarget)
    next.focus()
  })
}


function setConnected(connected, session = {}) {
  state.connected = connected
  setTab(connected ? "gpu" : "connection")
  state.session = connected ? session : null
  if (connected && state.lastLaunch && (state.lastLaunch.host !== session.host || state.lastLaunch.username !== session.username)) {
    state.lastLaunch = null
    saveLastLaunch()
  }
  byId("connection-dot").classList.toggle("connected", connected)
  byId("connection-label").textContent = connected ? `${session.username}@${session.host}` : "Chưa kết nối"
  byId("connection-badge").textContent = connected ? "CONNECTED" : "OFFLINE"
  byId("connection-badge").classList.toggle("online", connected)
  byId("connect-button").disabled = false
  byId("disconnect-button").disabled = !connected
  byId("refresh-button").disabled = !connected
  byId("logs-button").disabled = !connected
  byId("process-refresh").disabled = !connected
  byId("start-button").disabled = !connected
  if (!connected) {
    processCommands.clear()
    state.gpus = []
    state.serviceState = "stopped"
    renderGpus([])
    renderProcesses(null)
    renderGpuPicker([])
    byId("metric-service").textContent = "Chưa kết nối"
    byId("metric-service").className = "service-state idle"
    byId("service-tab-state").textContent = "Chưa kết nối"
    byId("service-tab-state").className = "tab-state"
    byId("metric-service-note").textContent = state.lastLaunch?.config?.model || "Chưa có model đang chạy"
    byId("service-run-info").textContent = state.lastLaunch?.pid ? `PID lần cuối ${state.lastLaunch.pid}` : "Chưa có PID"
    byId("tunnel-value").textContent = "Kết nối SSH để tạo lệnh tunnel"
    byId("connection-hint").textContent = state.defaultAuth
      ? "Bấm kết nối để dùng cấu hình mặc định phía backend; credential không gửi về browser."
      : state.defaultConnection
        ? "Host, port, username đã nạp; nhập password tại đây hoặc cấu hình credential local."
        : "Yêu cầu xác thực host key qua known_hosts."
    if (state.pollTimer) window.clearInterval(state.pollTimer)
    state.pollTimer = null
  } else {
    byId("connection-hint").textContent = `SSH ${session.port || 22} · ${session.auth_method || "đã xác thực"}`
    if (!state.pollTimer) state.pollTimer = window.setInterval(refreshData, 5000)
  }
}

function formatVram(mib) {
  return `${(mib / 1024).toFixed(1)} GiB`
}

function renderServiceStatus(service) {
  if (!service) return
  if (service.pid && service.config && state.session) {
    state.lastLaunch = {
      pid: String(service.pid),
      config: service.config,
      host: state.session.host,
      username: state.session.username,
    }
    saveLastLaunch()
  }
  const config = service.config || state.lastLaunch?.config || null
  const pid = service.pid || state.lastLaunch?.pid || null
  const ready = service.state === "running"
  const loading = service.state === "starting"
  const stopped = service.state === "stopped"
  const label = ready ? "Sẵn sàng" : loading ? "Đang nạp" : pid ? "Đã dừng" : "Chưa chạy"
  const statusClass = ready ? "ready" : loading ? "loading" : pid ? "stopped" : "idle"
  state.serviceState = service.state
  byId("metric-service").textContent = label
  byId("metric-service").className = `service-state ${statusClass}`
  byId("service-tab-state").textContent = label
  byId("service-tab-state").className = `tab-state ${statusClass}`
  byId("start-button").disabled = !state.connected || !stopped
  byId("stop-button").disabled = stopped
  byId("metric-service-note").textContent = config?.model || "Chưa có model đang chạy"
  const gpuIds = config?.gpu_ids?.length ? config.gpu_ids.join(", ") : "—"
  byId("service-run-info").textContent = pid
    ? `${stopped ? "PID lần cuối" : "PID"} ${pid} · GPU ${gpuIds}`
    : "Chưa có PID"
  const endpoint = byId("endpoint-value")
  const tunnel = byId("tunnel-value")
  if (ready && config?.port && state.session) {
    const port = Number(config.port)
    endpoint.textContent = `http://127.0.0.1:${port}/v1`
    const sshPort = state.session.port === 22 ? "" : `-p ${state.session.port} `
    tunnel.textContent = `ssh -N -L ${port}:127.0.0.1:${port} ${sshPort}${state.session.username}@${state.session.host}`
  } else if (loading) {
    endpoint.textContent = "Model đang nạp; đợi readiness check."
    tunnel.textContent = "Tunnel chỉ dùng được khi vLLM sẵn sàng."
  } else {
    endpoint.textContent = pid
      ? "vLLM đã dừng; mở Nhật ký để xem nguyên nhân."
      : "Chưa có vLLM process đang chạy."
    tunnel.textContent = "Chưa có tunnel: khởi chạy và đợi vLLM sẵn sàng trước."
  }
  if (loading || ready || (stopped && state.lastLaunch)) byId("logs").open = true
}

function renderGpus(gpus) {
  const grid = byId("gpu-grid")
  grid.replaceChildren()
  if (!gpus.length) {
    const empty = document.createElement("div")
    empty.className = "empty-state"
    empty.innerHTML = '<span class="empty-mark">—</span><strong>Chưa có GPU</strong><small>Kết nối SSH để tải trạng thái phần cứng.</small>'
    grid.append(empty)
    byId("last-updated").textContent = "Chưa cập nhật"
    return
  }
  for (const gpu of gpus) {
    const total = Math.max(gpu.memory_total_mib, 1)
    const memoryPct = Math.min(100, (gpu.memory_used_mib / total) * 100)
    const util = gpu.utilization_pct ?? 0
    const card = document.createElement("article")
    card.className = "gpu-card"

    const top = document.createElement("div")
    top.className = "gpu-card-top"
    const title = document.createElement("div")
    const name = document.createElement("h3")
    name.className = "gpu-name"
    const index = document.createElement("span")
    index.className = "gpu-index"
    index.textContent = `GPU ${gpu.index}`
    name.append(index, document.createTextNode(gpu.name))
    const subtitle = document.createElement("p")
    subtitle.className = "gpu-subtitle"
    subtitle.textContent = `DEVICE ${String(gpu.index).padStart(2, "0")}`
    title.append(name, subtitle)
    const load = document.createElement("span")
    load.className = `gpu-load ${util >= 90 ? "high" : ""}`.trim()
    load.textContent = `${Math.round(util)}% UTIL`
    top.append(title, load)

    const memoryRow = document.createElement("div")
    memoryRow.className = "gpu-stat-row"
    const memoryLabel = document.createElement("span")
    memoryLabel.textContent = "VRAM"
    const memoryValue = document.createElement("strong")
    memoryValue.textContent = `${formatVram(gpu.memory_used_mib)} / ${formatVram(gpu.memory_total_mib)}`
    memoryRow.append(memoryLabel, memoryValue)
    const track = document.createElement("div")
    track.className = "progress-track"
    const fill = document.createElement("div")
    fill.className = "progress-fill"
    fill.style.width = `${memoryPct}%`
    track.append(fill)

    const bottom = document.createElement("div")
    bottom.className = "gpu-card-bottom"
    bottom.textContent = `FREE ${formatVram(gpu.memory_free_mib)} · ${gpu.temperature_c == null ? "TEMP N/A" : `${Math.round(gpu.temperature_c)}°C`} · ${gpu.power_w == null ? "POWER N/A" : `${Math.round(gpu.power_w)}W`}`
    card.append(top, memoryRow, track, bottom)
    grid.append(card)
  }
  byId("last-updated").textContent = `Cập nhật ${new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`
}

function renderGpuPicker(gpus) {
  const picker = byId("gpu-picker")
  const previouslySelected = new Set([...picker.querySelectorAll('input[name="gpu_id"]:checked')].map((input) => Number(input.value)))
  picker.replaceChildren()
  if (!gpus.length) {
    picker.className = "gpu-picker empty-picker"
    picker.textContent = "Danh sách GPU sẽ hiện sau khi kết nối SSH."
    byId("selected-gpu-count").textContent = "Chọn GPU sau khi kết nối"
    return
  }
  picker.className = "gpu-picker"
  for (const gpu of gpus) {
    const label = document.createElement("label")
    label.className = "gpu-choice"
    const checkbox = document.createElement("input")
    checkbox.type = "checkbox"
    checkbox.name = "gpu_id"
    checkbox.value = String(gpu.index)
    checkbox.checked = previouslySelected.has(gpu.index)
    checkbox.addEventListener("change", updateSelectedGpuCount)
    const text = document.createElement("span")
    const strong = document.createElement("strong")
    strong.textContent = `GPU ${gpu.index}`
    const small = document.createElement("small")
    small.textContent = `${formatVram(gpu.memory_free_mib)} VRAM trống`
    text.append(strong, small)
    label.append(checkbox, text)
    picker.append(label)
  }
  updateSelectedGpuCount()
}

function updateSelectedGpuCount() {
  const count = document.querySelectorAll('input[name="gpu_id"]:checked').length
  byId("selected-gpu-count").textContent = count ? `${count} GPU · TP size ${count}` : "Chưa chọn GPU"
}

function processCell(row, value, className = "") {
  const cell = document.createElement("td")
  cell.textContent = value == null || value === "" ? "—" : String(value)
  if (className) cell.className = className
  row.append(cell)
  return cell
}

function renderProcesses(data, error = "") {
  const body = byId("process-body")
  const expanded = new Set([...body.querySelectorAll("details[open]")].map((item) => item.dataset.pid))
  body.replaceChildren()
  byId("process-owner").textContent = data?.current_user ? `SSH user: ${data.current_user}` : "SSH user: —"
  if (!data || !data.processes.length) {
    const row = document.createElement("tr")
    const cell = processCell(row, error || (data ? "Không có compute process đang dùng GPU." : "Kết nối SSH để xem process đang dùng GPU."))
    cell.colSpan = 8
    cell.className = "process-empty"
    body.append(row)
    return
  }
  for (const process of data.processes) {
    const row = document.createElement("tr")
    processCell(row, process.gpu_ids.map((id) => `GPU ${id}`).join(", "), "process-gpu")
    processCell(row, process.pid, "process-pid")
    processCell(row, process.owner || "Không rõ")
    const detailCell = document.createElement("td")
    const details = document.createElement("details")
    details.dataset.pid = String(process.pid)
    details.open = expanded.has(String(process.pid))
    const summary = document.createElement("summary")
    summary.textContent = process.command || process.process_name || "Không rõ"
    details.append(summary)
    const info = document.createElement("div")
    info.className = "process-detail"
    info.textContent = `Tên từ NVIDIA: ${process.process_name || "Không rõ"}\nExecutable: ${process.executable || "Không có quyền xem / không rõ"}\nPPID: ${process.parent_pid ?? "—"} · CPU: ${process.cpu_percent == null ? "N/A" : `${process.cpu_percent}%`} · RAM: ${process.rss_mib == null ? "N/A" : `${process.rss_mib} MiB`}`
    const command = document.createElement("div")
    const key = `${process.pid}:${process.owner}:${process.parent_pid}`
    command.textContent = processCommands.get(key) || "Mở chi tiết để đọc command line từ ps."
    details.addEventListener("toggle", async () => {
      if (!details.open || processCommands.has(key)) return
      command.textContent = "Đang đọc command line…"
      try {
        const result = await api(`/processes/${process.pid}/command`)
        processCommands.set(key, result.command_line)
        command.textContent = `Command line: ${result.command_line}`
      } catch (error) {
        command.textContent = `Không đọc được command line: ${error.message}`
      }
    })
    if (processCommands.has(key)) command.textContent = `Command line: ${processCommands.get(key)}`
    info.append(command)
    details.append(info)
    detailCell.append(details)
    row.append(detailCell)
    processCell(row, process.gpu_ids.map((id) => {
      const value = process.gpu_utilization?.[id]
      return `GPU ${id}: ${value == null ? "N/A" : `${value}%`}`
    }).join(" · "))
    processCell(row, process.used_memory_mib == null ? "N/A" : formatVram(process.used_memory_mib))
    processCell(row, `${process.elapsed || "—"} · ${process.state || "—"}`)
    const actions = document.createElement("td")
    const group = document.createElement("div")
    group.className = "process-actions"
    if (process.can_stop) {
      for (const action of [{ force: false, label: "Dừng · TERM" }, { force: true, label: "Buộc · KILL" }]) {
        const button = document.createElement("button")
        button.type = "button"
        button.className = action.force ? "button button-danger button-small" : "button button-outline button-small"
        button.textContent = action.label
        button.dataset.processPid = String(process.pid)
        button.dataset.processForce = String(action.force)
        group.append(button)
      }
    } else {
      const note = document.createElement("span")
      note.className = "process-denied"
      note.textContent = "Chỉ chủ sở hữu"
      group.append(note)
    }
    actions.append(group)
    row.append(actions)
    body.append(row)
  }
}

async function refreshProcesses() {
  if (!state.connected) return
  try {
    renderProcesses(await api("/processes"))
  } catch (error) {
    renderProcesses(null, error.message)
  }
}

async function refreshData() {
  if (!state.connected) return
  try {
    const [gpuData, service, setup] = await Promise.all([api("/gpus"), api("/service"), api("/setup")])
    state.gpus = gpuData.gpus
    renderGpus(state.gpus)
    renderGpuPicker(state.gpus)
    renderServiceStatus(service)
    byId("setup-status").textContent = `Thiết lập vLLM: ${setup.state === "ready" ? "Sẵn sàng" : setup.state === "installing" ? "Đang cài" : "Thất bại — kết nối lại để thử lại"}`
    byId("setup-log").textContent = setup.log || (setup.state === "installing" ? "Đang chờ tiến trình cài hiện có; xem thêm Nhật ký vLLM." : "Chưa có nhật ký thiết lập.")
    if (setup.state !== "ready" && byId("vllm-executable").value.trim() === "vllm") byId("start-button").disabled = true
    await refreshProcesses()
    if (service.state !== "stopped" || byId("logs").open) await refreshLogs()
  } catch (error) {
    notify(error.message, "error")
  }
}

async function refreshLogs() {
  if (!state.connected || state.logsLoading) return
  state.logsLoading = true
  try {
    const result = await api("/logs")
    const output = byId("log-output")
    output.textContent = result.text || "Chưa có log vLLM."
    output.scrollTop = output.scrollHeight
  } catch (error) {
    notify(error.message, "error")
  } finally {
    state.logsLoading = false
  }
}
byId("logs").addEventListener("toggle", () => {
  if (byId("logs").open && state.connected) refreshLogs()
})

byId("connection-form").addEventListener("submit", async (event) => {
  event.preventDefault()
  const password = byId("ssh-password").value
  const privateKey = byId("ssh-private-key").value
  const useDefault = !password && !privateKey
  if (useDefault && state.defaultConnection) {
    const differs =
      byId("ssh-host").value.trim() !== state.defaultConnection.host ||
      Number(byId("ssh-port").value) !== state.defaultConnection.port ||
      byId("ssh-username").value.trim() !== state.defaultConnection.username
    if (differs) {
      notify("Cấu hình mặc định lấy từ BACKEND/.env; sửa file đó hoặc nhập credential thủ công.", "error")
      return
    }
  }
  if (useDefault && !state.defaultAuth) {
    notify("Nhập password/private key hoặc cấu hình credential mặc định trong BACKEND/.env.", "error")
    return
  }
  byId("connect-button").disabled = true
  try {
    const session = useDefault
      ? await api("/session/connect-default", { method: "POST" })
      : await api("/session/connect", {
          method: "POST",
          body: JSON.stringify({
            host: byId("ssh-host").value.trim(),
            port: Number(byId("ssh-port").value),
            username: byId("ssh-username").value.trim(),
            ...(privateKey
              ? { private_key: privateKey, private_key_passphrase: byId("ssh-key-passphrase").value || null }
              : { password }),
          }),
        })
    setConnected(true, session)
    notify(`Đã kết nối ${session.username}@${session.host}. Đang đọc GPU...`, "success")
    await refreshData()
  } catch (error) {
    notify(error.message, "error")
  } finally {
    byId("ssh-password").value = ""
    byId("ssh-private-key").value = ""
    byId("ssh-key-passphrase").value = ""
    byId("connect-button").disabled = false
  }
})

byId("disconnect-button").addEventListener("click", async () => {
  try {
    await api("/session", { method: "DELETE" })
    setConnected(false)
    byId("log-output").textContent = "Đã ngắt phiên SSH."
    notify("Đã ngắt kết nối SSH.", "success")
  } catch (error) {
    notify(error.message, "error")
  }
})

byId("refresh-button").addEventListener("click", refreshData)
byId("logs-button").addEventListener("click", refreshLogs)
byId("process-refresh").addEventListener("click", refreshProcesses)
byId("process-body").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-process-pid]")
  if (!button) return
  const pid = Number(button.dataset.processPid)
  const force = button.dataset.processForce === "true"
  const confirmation = force
    ? `Gửi SIGKILL tới PID ${pid}? Tiến trình sẽ bị buộc dừng; dữ liệu chưa lưu có thể mất.`
    : `Gửi SIGTERM tới PID ${pid} để dừng nhẹ?`
  if (!window.confirm(confirmation)) return
  button.disabled = true
  try {
    const result = await api(`/processes/${pid}/stop`, {
      method: "POST",
      body: JSON.stringify({ force }),
    })
    notify(`Đã gửi ${result.signal} tới PID ${pid}.`, "success")
    await refreshData()
  } catch (error) {
    notify(error.message, "error")
    await refreshProcesses()
  }
})


byId("model-preset").addEventListener("change", () => {
  const preset = byId("model-preset").value
  if (preset !== "custom") byId("model-id").value = preset
})
byId("model-id").addEventListener("input", () => {
  const modelId = byId("model-id").value.trim()
  const isPreset = [...byId("model-preset").options].some((option) => option.value === modelId)
  byId("model-preset").value = isPreset ? modelId : "custom"
})

byId("service-form").addEventListener("submit", async (event) => {
  event.preventDefault()
  const gpuIds = [...document.querySelectorAll('input[name="gpu_id"]:checked')].map((input) => Number(input.value))
  if (!gpuIds.length) {
    notify("Chọn ít nhất một GPU đã được cấp cho bạn.", "error")
    return
  }
  setTab("vllm")
  byId("logs").open = true
  byId("start-button").disabled = true
  try {
    const result = await api("/service", {
      method: "POST",
      body: JSON.stringify({
        model: byId("model-id").value.trim(),
        gpu_ids: gpuIds,
        max_model_len: Number(byId("max-model-len").value),
        gpu_memory_utilization: Number(byId("gpu-memory-utilization").value),
        port: Number(byId("service-port").value),
        tool_call_parser: byId("tool-call-parser").value,
        vllm_executable: byId("vllm-executable").value.trim(),
      }),
    })
    state.lastLaunch = {
      pid: String(result.pid),
      config: result.config,
      host: state.session?.host,
      username: state.session?.username,
    }
    saveLastLaunch()
    renderServiceStatus({ state: "starting", pid: result.pid, ready: false, config: result.config })
    notify(`Đã gửi lệnh khởi chạy vLLM · PID ${result.pid || "đang khởi tạo"}.`, "success")
    await refreshData()
    await refreshLogs()
  } catch (error) {
    await refreshLogs()
    notify(error.message, "error")
  } finally {
    byId("start-button").disabled = !state.connected || state.serviceState !== "stopped"
  }
})

byId("stop-button").addEventListener("click", async () => {
  byId("stop-button").disabled = true
  try {
    const result = await api("/service", { method: "DELETE" })
    notify(`vLLM: ${result.state}.`, "success")
    await refreshData()
  } catch (error) {
    notify(error.message, "error")
    byId("stop-button").disabled = !state.connected
  }
})

async function initialize() {
  try {
    const defaults = await api("/session/defaults")
    state.defaultAuth = defaults.has_credentials
    state.defaultConnection = defaults.host && defaults.username
      ? { host: defaults.host, port: defaults.port, username: defaults.username }
      : null
    if (defaults.host) byId("ssh-host").value = defaults.host
    if (defaults.port) byId("ssh-port").value = String(defaults.port)
    if (defaults.username) byId("ssh-username").value = defaults.username
    if (defaults.vllm_executable) byId("vllm-executable").value = defaults.vllm_executable
    const session = await api("/session")
    setConnected(session.connected, session)
    if (session.connected) await refreshData()
    if (session.connected && state.lastLaunch) setTab("vllm")
  } catch (error) {
    notify(`Backend không phản hồi: ${error.message}`, "error")
  }
}

initialize()
